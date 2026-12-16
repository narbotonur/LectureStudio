"""Local statement imports, category totals, and monthly limits."""
from collections import Counter
from contextlib import closing
import csv
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3


@dataclass(frozen=True)
class Transaction:
    day: str
    description: str
    cents: int


def csv_table(path):
    path = Path(path)
    if path.stat().st_size > 20 << 20:
        raise ValueError('Choose a CSV file up to 20 MB.')
    data = path.read_bytes()
    for encoding in ('utf-8-sig', 'utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else 'cp1251'):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError('Save the statement as a UTF-8 CSV and try again.')
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=',;\t')
        reader = csv.reader(io.StringIO(text), dialect)
        header = tuple(value.strip() for value in next(reader))
        rows = [row for row in reader if any(value.strip() for value in row)]
    except (csv.Error, StopIteration):
        raise ValueError('Could not read a CSV header and transactions.') from None
    if len(header) < 3 or len(header) > 70 or not rows or len(rows) > 50_000:
        raise ValueError('Choose a CSV with a header and 1 to 50,000 transactions.')
    return header, rows


def money_cents(value, decimal_mark='.'):
    clean = value.strip().replace('−', '-').replace(' ', '').replace('\u00a0', '').replace('\u202f', '')
    if clean.startswith('(') and clean.endswith(')'):
        clean = '-' + clean[1:-1]
    if decimal_mark not in ('.', ','):
        raise ValueError('Choose the statement’s decimal separator.')
    separator = ',' if decimal_mark == '.' else '.'
    whole = clean.split(decimal_mark, 1)[0]
    grouping = re.escape(separator)
    if separator in whole and not re.fullmatch(rf'[+-]?\d{{1,3}}(?:{grouping}\d{{3}})+', whole):
        raise ValueError('Amount has invalid thousands separators.')
    if separator in clean[len(whole):]:
        raise ValueError('Amount has an invalid fraction.')
    clean = clean.replace(separator, '').replace(decimal_mark, '.')
    if not re.fullmatch(r'[+-]?\d+(?:\.\d{1,2})?', clean):
        raise ValueError('Enter an amount with up to two decimal places.')
    try:
        minor = int(Decimal(clean) * 100)
        if abs(minor) > 99_999_999_999_999:
            raise ValueError('Amount is too large.')
        return minor
    except InvalidOperation:
        raise ValueError('Invalid amount.') from None


def dollars(cents):
    sign = '−' if cents < 0 else ''
    whole, fraction = divmod(abs(cents), 100)
    return f'{sign}{whole:,}.{fraction:02}'


def parse_transactions(rows, fields, date_order, decimal_mark, *, expenses_positive=False):
    result = []
    column_day, column_description, column_amount = fields
    if any(type(column) is not int or column < 0 for column in fields) or len(set(fields)) != 3:
        raise ValueError('Choose three different CSV columns.')
    if date_order not in ('ISO', 'DMY', 'MDY'):
        raise ValueError('Choose a date format.')
    for index, row in enumerate(rows, 2):
        try:
            day = row[column_day].strip()
            if date_order == 'ISO':
                parsed = date.fromisoformat(day)
            else:
                pattern = '%d/%m/%Y' if date_order == 'DMY' else '%m/%d/%Y'
                parsed = datetime.strptime(day.replace('.', '/').replace('-', '/'), pattern).date()
            description = ' '.join(row[column_description].split())
            cents = money_cents(row[column_amount], decimal_mark)
            if not description or len(description) > 400:
                raise ValueError('Missing or long description.')
        except (ValueError, IndexError):
            raise ValueError(f'CSV row {index} could not be read. Check its date, description, and amount.') from None
        result.append(Transaction(parsed.isoformat(), description, -cents if expenses_positive else cents))
    return result


class BudgetStore:
    def __init__(self, root):
        self.path = Path(root) / 'personal-budget.sqlite3'
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS transactions (
                    id TEXT PRIMARY KEY, day TEXT NOT NULL, description TEXT NOT NULL,
                    cents INTEGER NOT NULL, currency TEXT NOT NULL, account TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Uncategorized');
                CREATE INDEX IF NOT EXISTS transaction_month ON transactions(day,currency);
                CREATE TABLE IF NOT EXISTS limits (
                    month TEXT NOT NULL, currency TEXT NOT NULL, category TEXT NOT NULL,
                    cents INTEGER NOT NULL, PRIMARY KEY(month,currency,category));
            """)

    def import_transactions(self, rows, currency, account):
        currency, account = currency.strip().upper(), account.strip()
        if not re.fullmatch(r'[A-Z]{3}', currency) or not 1 <= len(account) <= 80:
            raise ValueError('Enter a three-letter currency code and an account name.')
        counts = Counter()
        records = []
        for row in rows:
            key = (account, currency, row.day, row.description, row.cents)
            counts[key] += 1
            identity = hashlib.sha256(json.dumps((*key, counts[key]), ensure_ascii=False).encode()).hexdigest()
            records.append((identity, row.day, row.description, row.cents, currency, account))
        with closing(sqlite3.connect(self.path)) as db, db:
            before = db.total_changes
            db.executemany('''INSERT OR IGNORE INTO transactions (id,day,description,cents,currency,account)
                              VALUES (?,?,?,?,?,?)''', records)
            return db.total_changes - before

    def transactions(self, month, currency):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute('''SELECT id,day,description,cents,category,account FROM transactions
                                 WHERE substr(day,1,7)=? AND currency=? ORDER BY day DESC, rowid DESC''',
                              (month, currency)).fetchall()

    def currencies(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [row[0] for row in db.execute('SELECT DISTINCT currency FROM transactions UNION '
                                                 'SELECT DISTINCT currency FROM limits ORDER BY 1')]

    def categorize(self, identity, category):
        category = ' '.join(category.split()) or 'Uncategorized'
        if len(category) > 80:
            raise ValueError('Choose a category name up to 80 characters.')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('UPDATE transactions SET category=? WHERE id=?', (category, identity))

    def set_limit(self, month, currency, category, cents):
        category = ' '.join(category.split())
        if not 1 <= len(category) <= 80 or cents < 0 or not re.fullmatch(r'[A-Z]{3}', currency):
            raise ValueError('Enter a category, currency, and a positive limit (or 0 to remove it).')
        with closing(sqlite3.connect(self.path)) as db, db:
            if cents:
                db.execute('INSERT OR REPLACE INTO limits VALUES (?,?,?,?)', (month, currency, category, cents))
            else:
                db.execute('DELETE FROM limits WHERE month=? AND currency=? AND category=?', (month, currency, category))

    def limits(self, month, currency):
        with closing(sqlite3.connect(self.path)) as db:
            return dict(db.execute('SELECT category,cents FROM limits WHERE month=? AND currency=?', (month, currency)))
