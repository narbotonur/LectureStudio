"""View and categorize spending, import statements, and set budget limits."""
import datetime as dt
import sqlite3

from PyQt5.QtCore import QDate, Qt
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog,
                             QFileDialog, QFormLayout, QHeaderView, QHBoxLayout, QInputDialog,
                             QLineEdit, QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from annie.gui.design import apply_theme, button, label
from annie.personal_budget import BudgetStore, csv_table, dollars, money_cents, parse_transactions


def _table(columns, *, stretch=None):
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.verticalHeader().hide()
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    if stretch is not None:
        table.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.Stretch)
    return table


def _fill(table, data):
    table.clearContents()
    table.setRowCount(len(data))
    for row, values in enumerate(data):
        for col, value in enumerate(values):
            table.setItem(row, col, QTableWidgetItem(str(value)))


class StatementDialog(QDialog):
    def __init__(self, header, rows, currency, parent):
        super().__init__(parent)
        self.setWindowTitle('Map statement columns')
        self.header, self.rows, self.values = header, rows, None
        self.resize(520, 410)
        layout = QFormLayout(self)
        self.columns = []
        hints = (('Date', 'date', 'дата'), ('Description', 'description', 'memo', 'payee', 'описание', 'детали'),
                 ('Amount', 'amount', 'total', 'сумма'))
        for index, (title, *names) in enumerate(hints):
            choice = QComboBox()
            choice.addItems([f'{n + 1}. {value or "(empty heading)"}' for n, value in enumerate(header)])
            choice.setCurrentIndex(next((n for n, value in enumerate(header) if value.casefold() in names), index))
            self.columns.append(choice)
            layout.addRow(title, choice)
        self.dates = QComboBox()
        for title, value in (('YYYY-MM-DD', 'ISO'), ('DD/MM/YYYY or DD.MM.YYYY', 'DMY'),
                             ('MM/DD/YYYY', 'MDY')):
            self.dates.addItem(title, value)
        layout.addRow('Dates in the CSV', self.dates)
        self.mark = QComboBox()
        self.mark.addItems(['.', ','])
        layout.addRow('Decimal separator', self.mark)
        self.currency = QLineEdit(currency)
        self.currency.setMaxLength(3)
        layout.addRow('Currency code', self.currency)
        self.account = QLineEdit('Main account')
        self.account.setMaxLength(80)
        layout.addRow('Account', self.account)
        self.expenses_positive = QCheckBox('Reverse signs (my CSV lists expenses as positive)')
        layout.addRow(self.expenses_positive)
        self.status = label('')
        self.status.setWordWrap(True)
        layout.addRow(self.status)
        actions = QHBoxLayout()
        actions.addWidget(button('Cancel', self.reject))
        actions.addWidget(button('Preview import', self._preview, 'primary'))
        layout.addRow(actions)
        apply_theme(self)

    def _preview(self):
        fields = [choice.currentIndex() for choice in self.columns]
        try:
            rows = parse_transactions(self.rows, fields, self.dates.currentData(), self.mark.currentText(),
                                      expenses_positive=self.expenses_positive.isChecked())
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        incoming = sum(row.cents for row in rows if row.cents > 0)
        outgoing = -sum(row.cents for row in rows if row.cents < 0)
        currency = self.currency.text().strip().upper()
        account = self.account.text().strip()
        if len(currency) != 3 or not currency.isascii() or not currency.isalpha() or not account:
            self.status.setText('Enter a three-letter currency code and an account name.')
            return
        preview = (f'{len(rows):,} rows for {account} ({currency})\n'
                   f'Income: {dollars(incoming)}\nSpending: {dollars(outgoing)}\n\n'
                   f'First row: {rows[0].day} · {rows[0].description} · {dollars(rows[0].cents)}')
        confirmation = QMessageBox(QMessageBox.Question, 'Import these transactions?', preview,
                                   QMessageBox.Yes | QMessageBox.Cancel, self)
        confirmation.setTextFormat(Qt.PlainText)
        confirmation.setDefaultButton(QMessageBox.Cancel)
        if confirmation.exec_() == QMessageBox.Yes:
            self.values = rows, currency, account
            self.accept()


class BudgetDialog(QDialog):
    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.store = BudgetStore(root)
        self.rows = []
        self.setWindowTitle('Personal budget')
        self.resize(790, 650)
        layout = QVBoxLayout(self)
        layout.addWidget(label('Personal budget', 'title'))
        row = QHBoxLayout()
        self.month = QDateEdit(QDate.currentDate())
        self.month.setDisplayFormat('MMMM yyyy')
        self.month.setAccessibleName('Budget month')
        self.month.setMinimumWidth(175)
        row.addWidget(self.month)
        self.currency = QComboBox()
        self.currency.setAccessibleName('Budget currency')
        row.addWidget(self.currency)
        row.addStretch()
        row.addWidget(button('Import bank CSV…', self._import_file, 'primary'))
        layout.addLayout(row)
        self.summary = label('', 'section')
        layout.addWidget(self.summary)
        self.table = _table(['Date', 'Description', 'Amount', 'Category', 'Account'], stretch=1)
        layout.addWidget(self.table, 3)
        row = QHBoxLayout()
        row.addWidget(button('Set transaction category…', self._category))
        row.addWidget(button('Set monthly limit…', self._limit))
        row.addStretch()
        layout.addLayout(row)
        self.categories = _table(['Category', 'Spent', 'Limit', 'Left'], stretch=0)
        layout.addWidget(self.categories, 2)
        self.status = label('Import a statement with date, description, and a signed amount.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addWidget(button('Close', self.accept), alignment=Qt.AlignRight)
        self.month.dateChanged.connect(self._refresh)
        self.currency.currentTextChanged.connect(self._refresh)
        self._load_currencies()
        apply_theme(self)

    def _load_currencies(self, selected=None):
        self.currency.blockSignals(True)
        self.currency.clear()
        self.currency.addItems(self.store.currencies() or ['KZT'])
        if selected:
            self.currency.setCurrentText(selected)
        self.currency.blockSignals(False)
        self._refresh()

    def _refresh(self):
        month, currency = self.month.date().toString('yyyy-MM'), self.currency.currentText()
        try:
            self.rows = self.store.transactions(month, currency)
            limits = self.store.limits(month, currency)
        except sqlite3.Error as exc:
            self.status.setText(f'Could not read your local budget. {exc}')
            return
        income, spending, categories = 0, 0, {}
        for _, _, _, cents, category, _ in self.rows:
            income += max(0, cents)
            spending += max(0, -cents)
            categories[category] = categories.get(category, 0) + max(0, -cents)
        self.summary.setText(f'Income {dollars(income)}  ·  Spending {dollars(spending)}'
                             f'  ·  Net {dollars(income - spending)} {currency}')
        _fill(self.table, [(day, desc, dollars(cents), category, account)
                           for _, day, desc, cents, category, account in self.rows])
        _fill(self.categories, [(category, dollars(categories.get(category, 0)),
                                 dollars(limits[category]) if category in limits else '—',
                                 dollars(limits[category] - categories.get(category, 0)) if category in limits else '—')
                                for category in sorted(categories.keys() | limits.keys(), key=str.casefold)])

    def _import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Open bank statement', '', 'CSV files (*.csv *.tsv)')
        if not path:
            return
        try:
            dialog = StatementDialog(*csv_table(path), self.currency.currentText(), self)
            if dialog.exec_() != QDialog.Accepted:
                return
            rows, currency, account = dialog.values
            added = self.store.import_transactions(rows, currency, account)
            self._load_currencies(currency)
            day = QDate.fromString(max(transaction.day for transaction in rows), Qt.ISODate)
            self.month.setDate(day)
            self.status.setText(f'Imported {added:,} transactions. Skipped {len(rows) - added:,} already present.')
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.status.setText(str(exc))

    def _category(self):
        row = self.table.currentRow()
        if row < 0:
            self.status.setText('Select a transaction first.')
            return
        identity, _, _, _, current, _ = self.rows[row]
        category, ok = QInputDialog.getText(self, 'Transaction category', 'Category', text=current)
        if ok:
            try:
                self.store.categorize(identity, category)
                self._refresh()
            except (ValueError, sqlite3.Error) as exc:
                self.status.setText(str(exc))

    def _limit(self):
        category, ok = QInputDialog.getText(self, 'Monthly limit', 'Category')
        if not ok or not category.strip():
            return
        currency = self.currency.currentText()
        amount, ok = QInputDialog.getText(self, 'Monthly limit', f'Amount in {currency} (0 removes the limit)')
        if ok:
            try:
                self.store.set_limit(self.month.date().toString('yyyy-MM'), currency, category, money_cents(amount))
                self._refresh()
            except (ValueError, sqlite3.Error) as exc:
                self.status.setText(str(exc))
