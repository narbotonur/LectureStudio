"""Editable flashcards (basic & cloze), standalone decks, and persistent FSRS review state."""
from contextlib import closing
import csv
from datetime import datetime, timedelta, timezone
import difflib
import hashlib
import io
import json
from pathlib import Path
import random
import re
import sqlite3
import time
import uuid

from annie.lecture_archive import library_entries

TZ = timezone(timedelta(hours=5))
_CLOZE_RE = re.compile(r'\{\{(?:c\d+::)?(.*?)(?:::(.*?))?\}\}', re.DOTALL)


def is_cloze_text(text):
    return bool(isinstance(text, str) and _CLOZE_RE.search(text))


def cloze_answers(text):
    if not isinstance(text, str):
        return []
    return [m.group(1).strip() for m in _CLOZE_RE.finditer(text) if m.group(1).strip()]


def cloze_answer_text(text):
    return ' · '.join(cloze_answers(text))


def render_cloze_front(text):
    if not isinstance(text, str):
        return ''

    def _repl(match):
        hint = (match.group(2) or '').strip()
        return f'[ {hint} ]' if hint else '[ … ]'

    return _CLOZE_RE.sub(_repl, text)


def render_cloze_back(text):
    if not isinstance(text, str):
        return ''
    return _CLOZE_RE.sub(lambda m: f"[{m.group(1).strip()}]", text)


def format_interval_delta(delta):
    seconds = max(0, int(delta.total_seconds()))
    if seconds < 600:
        return '< 10m'
    minutes = round(seconds / 60)
    if minutes < 60:
        return f'{minutes}m'
    hours = round(seconds / 3600)
    if hours < 24:
        return f'{hours}h'
    days = round(seconds / 86400)
    if days < 30:
        return f'{days}d'
    months = max(1, round(days / 30))
    return f'{months}mo'


def parse_cards(text):
    if '```tsv' in text.casefold():
        start = text.casefold().index('```tsv') + len('```tsv')
        text = text[start:].split('```', 1)[0]
    text = text.strip()
    if '\t' not in text:
        text = text.replace('\\t', '\t')
    rows = []
    for fields in csv.reader(io.StringIO(text), delimiter='\t'):
        if len(fields) < 2 or not fields[0].strip() or not fields[1].strip():
            continue
        front, back = (field.strip() for field in fields[:2])
        if (front.casefold(), back.casefold()) in (('front', 'back'), ('<front>', '<back>')):
            continue
        rows.append((front, back, fields[2].strip() if len(fields) > 2 else ''))
    return rows


def export_tsv(rows):
    output = io.StringIO(newline='')
    csv.writer(output, delimiter='\t', lineterminator='\n').writerows(rows)
    return output.getvalue()


def _cards(document, path=None):
    deck_id = f"lecture:{document['id']}"
    title = document.get('title') or document['source_name']
    course = document.get('course') or ''
    for front, back, tags in parse_cards(document.get('cards', '')):
        identity = hashlib.sha256(f"{document['id']}\0{front}\0{back}".encode()).hexdigest()
        yield {
            'id': identity,
            'deck_id': deck_id,
            'deck_name': title,
            'course': course,
            'source': 'lecture',
            'lecture_path': str(path) if path else '',
            'front': front,
            'back': back,
            'hint': '',
            'tags': tags,
            'kind': 'cloze' if is_cloze_text(front) else 'basic',
            'title': title,
        }


def _clean_text(value, what, max_len=4000, required=True):
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'Enter {what}.')
    if len(text) > max_len:
        raise ValueError(f'{what.capitalize()} must be at most {max_len} characters.')
    return text


def _normalize_compare(text):
    text = re.sub(r'[^\w\s]', ' ', str(text or '').casefold())
    return ' '.join(text.split())


class CardReviews:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'card-reviews.sqlite3'

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript("""
            CREATE TABLE IF NOT EXISTS card_schedule (id TEXT PRIMARY KEY, state TEXT, due TEXT);
            CREATE TABLE IF NOT EXISTS card_reviews (id TEXT, reviewed TEXT, rating INTEGER);
            CREATE TABLE IF NOT EXISTS decks (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                course TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                created REAL NOT NULL,
                updated REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS custom_cards (
                id TEXT PRIMARY KEY,
                deck_id TEXT NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
                front TEXT NOT NULL,
                back TEXT NOT NULL,
                hint TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL DEFAULT 'basic',
                created REAL NOT NULL,
                updated REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS custom_cards_deck ON custom_cards(deck_id, created);
            CREATE INDEX IF NOT EXISTS card_reviews_id ON card_reviews(id, reviewed);
        """)
        return db

    # ── Custom Deck & Card Management ────────────────────────

    def create_deck(self, name, course='', description='', now=None):
        name = _clean_text(' '.join(str(name or '').split()), 'a deck name', max_len=100)
        course = ' '.join(str(course or '').split())[:100]
        description = _clean_text(description, 'a description', max_len=500, required=False)
        ts = time.time() if now is None else float(now)
        deck_id = uuid.uuid4().hex
        with closing(self._connect()) as db, db:
            db.execute(
                'INSERT INTO decks (id, name, course, description, created, updated) VALUES (?, ?, ?, ?, ?, ?)',
                (deck_id, name, course, description, ts, ts),
            )
            return dict(db.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone())

    def rename_deck(self, deck_id, name, course='', description='', now=None):
        if str(deck_id).startswith('lecture:'):
            raise ValueError('Lecture decks take their title from the lecture.')
        name = _clean_text(' '.join(str(name or '').split()), 'a deck name', max_len=100)
        course = ' '.join(str(course or '').split())[:100]
        description = _clean_text(description, 'a description', max_len=500, required=False)
        ts = time.time() if now is None else float(now)
        with closing(self._connect()) as db, db:
            changed = db.execute(
                'UPDATE decks SET name=?, course=?, description=?, updated=? WHERE id=?',
                (name, course, description, ts, deck_id),
            ).rowcount
            if not changed:
                raise ValueError('Deck was not found.')
            return dict(db.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone())

    def delete_deck(self, deck_id):
        if str(deck_id).startswith('lecture:'):
            raise ValueError('Lecture-linked decks are managed inside their lecture.')
        with closing(self._connect()) as db, db:
            card_ids = [r['id'] for r in db.execute('SELECT id FROM custom_cards WHERE deck_id=?', (deck_id,))]
            changed = db.execute('DELETE FROM decks WHERE id=?', (deck_id,)).rowcount
            if not changed:
                raise ValueError('Deck was not found.')
            for cid in card_ids:
                db.execute('DELETE FROM card_schedule WHERE id=?', (cid,))

    def get_or_create_deck(self, name, course='', description='', now=None):
        target = ' '.join(str(name or '').split()).casefold()
        if not target:
            raise ValueError('Enter a deck name.')
        with closing(self._connect()) as db:
            for row in db.execute('SELECT * FROM decks ORDER BY updated DESC'):
                if row['name'].strip().casefold() == target:
                    return dict(row)
        return self.create_deck(name, course=course, description=description, now=now)

    def add_card(self, deck_id, front, back='', hint='', tags='', kind=None, now=None):
        if str(deck_id).startswith('lecture:'):
            raise ValueError('Add custom cards to a personal deck, or edit the lecture deck inside Lectures.')
        front = _clean_text(front, 'a question / front', max_len=4000)
        inferred_kind = 'cloze' if is_cloze_text(front) else 'basic'
        card_kind = kind or inferred_kind
        back_clean = str(back or '').strip()
        if card_kind == 'cloze' and not back_clean:
            back_clean = cloze_answer_text(front)
        back_clean = _clean_text(back_clean, 'an answer / back', max_len=4000)
        hint = _clean_text(hint, 'a hint', max_len=300, required=False)
        tags = ' '.join(str(tags or '').split())[:160]
        ts = time.time() if now is None else float(now)
        card_id = uuid.uuid4().hex
        with closing(self._connect()) as db, db:
            if not db.execute('SELECT 1 FROM decks WHERE id=?', (deck_id,)).fetchone():
                raise ValueError('Choose a saved deck first.')
            db.execute(
                '''INSERT INTO custom_cards
                   (id, deck_id, front, back, hint, tags, kind, created, updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (card_id, deck_id, front, back_clean, hint, tags, card_kind, ts, ts),
            )
            db.execute('UPDATE decks SET updated=? WHERE id=?', (ts, deck_id))
            return dict(db.execute('SELECT * FROM custom_cards WHERE id=?', (card_id,)).fetchone())

    def update_card(self, card_id, front, back='', hint='', tags='', deck_id=None, now=None):
        front = _clean_text(front, 'a question / front', max_len=4000)
        card_kind = 'cloze' if is_cloze_text(front) else 'basic'
        back_clean = str(back or '').strip()
        if card_kind == 'cloze' and not back_clean:
            back_clean = cloze_answer_text(front)
        back_clean = _clean_text(back_clean, 'an answer / back', max_len=4000)
        hint = _clean_text(hint, 'a hint', max_len=300, required=False)
        tags = ' '.join(str(tags or '').split())[:160]
        ts = time.time() if now is None else float(now)
        with closing(self._connect()) as db, db:
            existing = db.execute('SELECT deck_id FROM custom_cards WHERE id=?', (card_id,)).fetchone()
            if not existing:
                raise ValueError('Only custom cards can be edited here.')
            target_deck = deck_id or existing['deck_id']
            if not db.execute('SELECT 1 FROM decks WHERE id=?', (target_deck,)).fetchone():
                raise ValueError('Target deck was not found.')
            db.execute(
                '''UPDATE custom_cards
                   SET deck_id=?, front=?, back=?, hint=?, tags=?, kind=?, updated=?
                   WHERE id=?''',
                (target_deck, front, back_clean, hint, tags, card_kind, ts, card_id),
            )
            db.execute('UPDATE decks SET updated=? WHERE id=?', (ts, target_deck))
            return dict(db.execute('SELECT * FROM custom_cards WHERE id=?', (card_id,)).fetchone())

    def delete_card(self, card_id):
        with closing(self._connect()) as db, db:
            row = db.execute('SELECT deck_id FROM custom_cards WHERE id=?', (card_id,)).fetchone()
            if not row:
                raise ValueError('Card was not found.')
            db.execute('DELETE FROM custom_cards WHERE id=?', (card_id,))
            db.execute('DELETE FROM card_schedule WHERE id=?', (card_id,))
            db.execute('UPDATE decks SET updated=? WHERE id=?', (time.time(), row['deck_id']))

    def import_tsv(self, deck_id, text):
        rows = parse_cards(text)
        if not rows:
            raise ValueError('No valid tab-separated flashcards found.')
        count = 0
        for front, back, tags in rows:
            self.add_card(deck_id, front, back, tags=tags)
            count += 1
        return count

    def export_deck_tsv(self, deck_id):
        rows = [(c['front'], c['back'], c.get('tags', '')) for c in self.cards(deck_id=deck_id)]
        return export_tsv(rows)

    # ── Unified Catalog, Decks & Scheduling ──────────────────

    def _schedule_and_review_maps(self):
        schedule_map = {}
        stats_map = {}
        with closing(self._connect()) as db:
            for row in db.execute('SELECT id, state, due FROM card_schedule'):
                st_data = {}
                try:
                    st_data = json.loads(row['state']) if row['state'] else {}
                except (TypeError, ValueError):
                    st_data = {}
                schedule_map[row['id']] = {
                    'due': row['due'],
                    'state': st_data.get('state', 0),
                    'stability': float(st_data.get('stability') or 0.0),
                    'difficulty': float(st_data.get('difficulty') or 0.0),
                    'step': st_data.get('step'),
                    'last_review': st_data.get('last_review'),
                    'raw_state': row['state'],
                }
            for row in db.execute('SELECT id, rating, reviewed FROM card_reviews ORDER BY rowid ASC'):
                entry = stats_map.setdefault(row['id'], {'reps': 0, 'lapses': 0, 'last_rating': None})
                entry['reps'] += 1
                if int(row['rating']) == 1:
                    entry['lapses'] += 1
                entry['last_rating'] = int(row['rating'])
        return schedule_map, stats_map

    def _enrich_card(self, raw, schedule_map, stats_map, now):
        cid = raw['id']
        sched = schedule_map.get(cid)
        st = stats_map.get(cid, {'reps': 0, 'lapses': 0, 'last_rating': None})
        due_dt = None
        if sched and sched.get('due'):
            try:
                due_dt = datetime.fromisoformat(sched['due'])
                if due_dt.tzinfo is None:
                    due_dt = due_dt.replace(tzinfo=timezone.utc)
            except ValueError:
                due_dt = None
        is_due = due_dt is None or due_dt <= now
        reps = st['reps']
        lapses = st['lapses']
        stability = sched['stability'] if sched else 0.0
        state_num = sched['state'] if sched else 0
        is_mastered = (reps >= 2 and stability >= 3.0 and not is_due) or (state_num == 2 and stability >= 3.0 and not is_due)
        is_leech = lapses >= 3
        return {
            **raw,
            'due_at': due_dt.isoformat() if due_dt else None,
            'is_due': is_due,
            'reps': reps,
            'lapses': lapses,
            'last_rating': st['last_rating'],
            'state': state_num,
            'stability': stability,
            'is_mastered': is_mastered,
            'is_leech': is_leech,
        }

    def cards(self, deck_id=None, now=None):
        now = now or datetime.now(timezone.utc)
        schedule_map, stats_map = self._schedule_and_review_maps()
        raw_cards = []
        seen = set()

        with closing(self._connect()) as db:
            sql = '''
                SELECT c.*, d.name AS deck_name, d.course AS course
                FROM custom_cards c
                JOIN decks d ON d.id = c.deck_id
            '''
            params = ()
            if deck_id and not str(deck_id).startswith('lecture:'):
                sql += ' WHERE c.deck_id = ?'
                params = (deck_id,)
            sql += ' ORDER BY c.created ASC'
            if not (deck_id and str(deck_id).startswith('lecture:')):
                for row in db.execute(sql, params):
                    seen.add(row['id'])
                    raw_cards.append({
                        'id': row['id'],
                        'deck_id': row['deck_id'],
                        'deck_name': row['deck_name'],
                        'course': row['course'],
                        'source': 'custom',
                        'lecture_path': '',
                        'front': row['front'],
                        'back': row['back'],
                        'hint': row['hint'],
                        'tags': row['tags'],
                        'kind': 'cloze' if is_cloze_text(row['front']) else (row['kind'] or 'basic'),
                        'title': row['deck_name'],
                    })

        if deck_id is None or str(deck_id).startswith('lecture:'):
            for path, document in library_entries(self.root):
                v_deck_id = f"lecture:{document['id']}"
                if deck_id and v_deck_id != deck_id:
                    continue
                for card in _cards(document, path=path):
                    if card['id'] not in seen:
                        seen.add(card['id'])
                        raw_cards.append(card)

        return [self._enrich_card(card, schedule_map, stats_map, now) for card in raw_cards]

    def decks(self, now=None):
        now = now or datetime.now(timezone.utc)
        all_cards = self.cards(now=now)
        by_deck = {}
        for c in all_cards:
            by_deck.setdefault(c['deck_id'], []).append(c)

        result = []
        with closing(self._connect()) as db:
            for row in db.execute('SELECT * FROM decks ORDER BY updated DESC, name COLLATE NOCASE'):
                items = by_deck.get(row['id'], [])
                total = len(items)
                due_n = sum(1 for c in items if c['is_due'])
                new_n = sum(1 for c in items if c['reps'] == 0)
                mastered_n = sum(1 for c in items if c['is_mastered'])
                leech_n = sum(1 for c in items if c['is_leech'])
                result.append({
                    'id': row['id'],
                    'name': row['name'],
                    'course': row['course'],
                    'description': row['description'],
                    'source': 'custom',
                    'lecture_path': '',
                    'total': total,
                    'due': due_n,
                    'new': new_n,
                    'mastered': mastered_n,
                    'leeches': leech_n,
                    'mastery_pct': round(100 * mastered_n / total) if total else 0,
                })

        for path, document in library_entries(self.root):
            v_deck_id = f"lecture:{document['id']}"
            items = by_deck.get(v_deck_id, [])
            if not items:
                continue
            total = len(items)
            due_n = sum(1 for c in items if c['is_due'])
            new_n = sum(1 for c in items if c['reps'] == 0)
            mastered_n = sum(1 for c in items if c['is_mastered'])
            leech_n = sum(1 for c in items if c['is_leech'])
            result.append({
                'id': v_deck_id,
                'name': document.get('title') or document['source_name'],
                'course': document.get('course') or '',
                'description': 'Synced from lecture notes',
                'source': 'lecture',
                'lecture_path': str(path),
                'total': total,
                'due': due_n,
                'new': new_n,
                'mastered': mastered_n,
                'leeches': leech_n,
                'mastery_pct': round(100 * mastered_n / total) if total else 0,
            })
        return result

    def due(self, now=None, deck_id=None):
        now = now or datetime.now(timezone.utc)
        for card in self.cards(deck_id=deck_id, now=now):
            if card['is_due']:
                yield card

    def study_queue(self, deck_id=None, mode='due', limit=60, now=None):
        now = now or datetime.now(timezone.utc)
        pool = self.cards(deck_id=deck_id, now=now)
        if mode == 'due':
            items = [c for c in pool if c['is_due']]
            items.sort(key=lambda c: (0 if c['due_at'] else 1, c['due_at'] or ''))
        elif mode == 'weak':
            items = [c for c in pool if c['is_leech'] or c['lapses'] >= 1 or c['last_rating'] in (1, 2)]
            items.sort(key=lambda c: (-c['lapses'], c['stability'], 0 if c['is_due'] else 1))
        else:
            # 'cram': prioritize leeches & overdue/unseen cards first
            items = list(pool)
            items.sort(key=lambda c: (0 if c['is_leech'] else 1, 0 if c['is_due'] else 1, c['stability']))
        return items[:limit] if limit else items

    def rate(self, identity, rating, now=None):
        from fsrs import Card, Rating, Scheduler
        now = now or datetime.now(timezone.utc)
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT state FROM card_schedule WHERE id=?', (identity,)).fetchone()
            card = Card.from_json(row[0]) if row else Card(card_id=int(identity[:12], 16), due=now)
            card, log = Scheduler().review_card(card, Rating(rating), now)
            db.execute('INSERT OR REPLACE INTO card_schedule VALUES (?,?,?)',
                       (identity, card.to_json(), card.due.isoformat()))
            db.execute('INSERT INTO card_reviews VALUES (?,?,?)',
                       (identity, log.review_datetime.isoformat(), int(log.rating)))
            return card.due

    def preview_intervals(self, identity, now=None):
        from fsrs import Card, Rating, Scheduler
        now = now or datetime.now(timezone.utc)
        with closing(self._connect()) as db:
            row = db.execute('SELECT state FROM card_schedule WHERE id=?', (identity,)).fetchone()
        scheduler = Scheduler()
        result = {}
        for rating_val in (1, 2, 3, 4):
            card = Card.from_json(row[0]) if row else Card(card_id=int(identity[:12], 16), due=now)
            next_card, _ = scheduler.review_card(card, Rating(rating_val), now)
            result[rating_val] = format_interval_delta(next_card.due - now)
        return result

    def snapshot_card_state(self, identity):
        with closing(self._connect()) as db:
            sched = db.execute('SELECT state, due FROM card_schedule WHERE id=?', (identity,)).fetchone()
            max_row = db.execute(
                'SELECT COALESCE(MAX(rowid), 0) AS m FROM card_reviews WHERE id=?',
                (identity,),
            ).fetchone()['m']
            return {
                'schedule': (sched['state'], sched['due']) if sched else None,
                'max_review_rowid': max_row,
            }

    def restore_card_state(self, identity, snapshot):
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            sched = snapshot.get('schedule') if snapshot else None
            if sched is None:
                db.execute('DELETE FROM card_schedule WHERE id=?', (identity,))
            else:
                db.execute('INSERT OR REPLACE INTO card_schedule VALUES (?,?,?)',
                           (identity, sched[0], sched[1]))
            max_rowid = int((snapshot or {}).get('max_review_rowid') or 0)
            db.execute('DELETE FROM card_reviews WHERE id=? AND rowid > ?', (identity, max_rowid))

    # ── Quiz, Type-Answer & Course Analytics ─────────────────

    @staticmethod
    def expected_answer(card):
        if card.get('kind') == 'cloze' or is_cloze_text(card.get('front', '')):
            ans = cloze_answer_text(card.get('front', ''))
            if ans:
                return ans
        return str(card.get('back') or '').strip()

    @classmethod
    def mcq_options(cls, card, pool, count=4, rng=None):
        correct = cls.expected_answer(card)
        distractors = []
        seen = {correct.casefold()}
        for other in pool:
            if other.get('id') == card.get('id'):
                continue
            cand = cls.expected_answer(other)
            if cand and cand.casefold() not in seen:
                seen.add(cand.casefold())
                distractors.append(cand)
        rand = rng or random.Random(card.get('id', correct))
        rand.shuffle(distractors)
        options = [correct, *distractors[:max(0, count - 1)]]
        rand.shuffle(options)
        return options

    @staticmethod
    def check_typed_answer(expected, typed):
        exp_norm = _normalize_compare(expected)
        typ_norm = _normalize_compare(typed)
        if not typ_norm:
            return {'verdict': 'wrong', 'similarity': 0.0, 'suggested_rating': 1, 'expected': expected, 'typed': typed}
        if typ_norm == exp_norm:
            return {'verdict': 'exact', 'similarity': 1.0, 'suggested_rating': 4, 'expected': expected, 'typed': typed}
        ratio = difflib.SequenceMatcher(None, exp_norm, typ_norm).ratio()
        if ratio >= 0.88:
            return {'verdict': 'exact', 'similarity': ratio, 'suggested_rating': 3, 'expected': expected, 'typed': typed}
        if ratio >= 0.65 or (len(typ_norm) >= 4 and typ_norm in exp_norm):
            return {'verdict': 'close', 'similarity': ratio, 'suggested_rating': 2, 'expected': expected, 'typed': typed}
        return {'verdict': 'wrong', 'similarity': ratio, 'suggested_rating': 1, 'expected': expected, 'typed': typed}

    def review_stats(self, days=112, now=None):
        now = (now or datetime.now(TZ)).astimezone(TZ)
        today = now.date()
        start_day = today - timedelta(days=max(1, days - 1))
        daily_counts = {}
        total_reviews = 0
        passed = 0
        with closing(self._connect()) as db:
            for row in db.execute('SELECT reviewed, rating FROM card_reviews'):
                total_reviews += 1
                if int(row['rating']) >= 2:
                    passed += 1
                try:
                    rev_dt = datetime.fromisoformat(row['reviewed'])
                    if rev_dt.tzinfo is None:
                        rev_dt = rev_dt.replace(tzinfo=timezone.utc)
                    day = rev_dt.astimezone(TZ).date()
                except ValueError:
                    continue
                if start_day <= day <= today:
                    key = day.isoformat()
                    daily_counts[key] = daily_counts.get(key, 0) + 1
        streak = 0
        cursor = today if daily_counts.get(today.isoformat(), 0) > 0 else today - timedelta(days=1)
        while daily_counts.get(cursor.isoformat(), 0) > 0:
            streak += 1
            cursor -= timedelta(days=1)
        all_cards = self.cards(now=now.astimezone(timezone.utc))
        return {
            'daily_counts': daily_counts,
            'today_reviews': daily_counts.get(today.isoformat(), 0),
            'total_reviews': total_reviews,
            'retention_pct': round(100 * passed / total_reviews) if total_reviews else 100,
            'streak_days': streak,
            'leech_count': sum(1 for c in all_cards if c['is_leech']),
        }

    def course_mastery(self, course_name, now=None):
        needle = ' '.join(str(course_name or '').split()).casefold()
        if not needle:
            return {'total': 0, 'due': 0, 'mastered': 0, 'mastery_pct': 0, 'deck_ids': []}
        tokens = [t for t in re.findall(r'[a-z0-9]+', needle) if len(t) >= 2]
        matched_decks = []
        for deck in self.decks(now=now):
            hay = f"{deck.get('course', '')} {deck.get('name', '')}".casefold()
            if needle in hay or (len(tokens) >= 2 and all(t in hay for t in tokens[:2])):
                matched_decks.append(deck)
        total = sum(d['total'] for d in matched_decks)
        due_n = sum(d['due'] for d in matched_decks)
        mastered_n = sum(d['mastered'] for d in matched_decks)
        return {
            'total': total,
            'due': due_n,
            'mastered': mastered_n,
            'mastery_pct': round(100 * mastered_n / total) if total else 0,
            'deck_ids': [d['id'] for d in matched_decks],
        }
