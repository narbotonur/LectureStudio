"""Local Exam Countdown, Mistake Notebook, and unified Study/Review Heatmap analytics."""
from contextlib import closing
import datetime as dt
import math
from pathlib import Path
import re
import sqlite3
import time
import uuid

from annie.config import DATA_DIR

TZ = dt.timezone(dt.timedelta(hours=5))
SEVERITIES = ('high', 'medium', 'low')


def _clean_required(value, what, max_len=2000):
    text = str(value or '').strip()
    if not text:
        raise ValueError(f'Enter {what}.')
    if len(text) > max_len:
        raise ValueError(f'{what.capitalize()} must be at most {max_len} characters.')
    return text


def _clean_short(value, max_len=120):
    return ' '.join(str(value or '').split())[:max_len]


def _validate_date(value):
    text = str(value or '').strip()
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        raise ValueError('Choose a valid exam date (YYYY-MM-DD).') from None
    return text


def _validate_time(value):
    text = str(value or '').strip()
    if text and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', text):
        raise ValueError('Exam time must use HH:MM.')
    return text


def _validate_weight(value):
    if value is None or str(value).strip() == '':
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise ValueError('Exam weight must be a percentage number.') from None
    if not math.isfinite(num) or not 0.0 <= num <= 100.0:
        raise ValueError('Exam weight must be between 0 and 100%.')
    return round(num, 2)


def _course_matches(a, b):
    na = ' '.join(str(a or '').split()).casefold()
    nb = ' '.join(str(b or '').split()).casefold()
    if not na or not nb:
        return False
    if na in nb or nb in na:
        return True
    ta = [t for t in re.findall(r'[a-z0-9]+', na) if len(t) >= 2]
    tb = [t for t in re.findall(r'[a-z0-9]+', nb) if len(t) >= 2]
    return len(ta) >= 2 and all(t in nb for t in ta[:2]) or (len(tb) >= 2 and all(t in na for t in tb[:2]))


class StudentHubStore:
    def __init__(self, root=None):
        self.root = Path(root or DATA_DIR)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'student_hub.sqlite3'

    def _connect(self):
        db = sqlite3.connect(str(self.path), timeout=5)
        db.row_factory = sqlite3.Row
        db.executescript('''
            CREATE TABLE IF NOT EXISTS exams (
                id TEXT PRIMARY KEY,
                course TEXT NOT NULL,
                title TEXT NOT NULL,
                exam_date TEXT NOT NULL,
                exam_time TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '',
                weight_pct REAL,
                notes TEXT NOT NULL DEFAULT '',
                completed INTEGER NOT NULL DEFAULT 0,
                created REAL NOT NULL,
                updated REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS mistakes (
                id TEXT PRIMARY KEY,
                course TEXT NOT NULL DEFAULT '',
                topic TEXT NOT NULL DEFAULT '',
                problem TEXT NOT NULL,
                what_went_wrong TEXT NOT NULL,
                correct_approach TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT '',
                severity TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'open',
                flashcard_id TEXT NOT NULL DEFAULT '',
                created REAL NOT NULL,
                updated REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS exams_date_idx ON exams(completed, exam_date, exam_time);
            CREATE INDEX IF NOT EXISTS mistakes_status_idx ON mistakes(status, updated);
        ''')
        return db

    # ── Exams ────────────────────────────────────────────────

    def list_exams(self, include_completed=False):
        with closing(self._connect()) as db:
            sql = 'SELECT * FROM exams'
            if not include_completed:
                sql += ' WHERE completed = 0'
            sql += ' ORDER BY completed ASC, exam_date ASC, exam_time ASC, updated DESC'
            return [dict(r) for r in db.execute(sql)]

    def add_exam(self, course, title, exam_date, exam_time='', location='', weight_pct=None, notes='', now=None):
        course = _clean_required(_clean_short(course, 100), 'a course name', 100)
        title = _clean_required(_clean_short(title, 120), 'an exam title', 120)
        exam_date = _validate_date(exam_date)
        exam_time = _validate_time(exam_time)
        location = _clean_short(location, 100)
        weight_pct = _validate_weight(weight_pct)
        notes = str(notes or '').strip()[:1000]
        ts = time.time() if now is None else float(now)
        eid = uuid.uuid4().hex
        with closing(self._connect()) as db, db:
            db.execute(
                '''INSERT INTO exams
                   (id, course, title, exam_date, exam_time, location, weight_pct, notes, completed, created, updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)''',
                (eid, course, title, exam_date, exam_time, location, weight_pct, notes, ts, ts),
            )
            return dict(db.execute('SELECT * FROM exams WHERE id=?', (eid,)).fetchone())

    def update_exam(self, exam_id, course, title, exam_date, exam_time='', location='', weight_pct=None, notes='', now=None):
        course = _clean_required(_clean_short(course, 100), 'a course name', 100)
        title = _clean_required(_clean_short(title, 120), 'an exam title', 120)
        exam_date = _validate_date(exam_date)
        exam_time = _validate_time(exam_time)
        location = _clean_short(location, 100)
        weight_pct = _validate_weight(weight_pct)
        notes = str(notes or '').strip()[:1000]
        ts = time.time() if now is None else float(now)
        with closing(self._connect()) as db, db:
            changed = db.execute(
                '''UPDATE exams SET course=?, title=?, exam_date=?, exam_time=?,
                   location=?, weight_pct=?, notes=?, updated=? WHERE id=?''',
                (course, title, exam_date, exam_time, location, weight_pct, notes, ts, exam_id),
            ).rowcount
            if not changed:
                raise ValueError('Exam was not found.')
            return dict(db.execute('SELECT * FROM exams WHERE id=?', (exam_id,)).fetchone())

    def set_exam_completed(self, exam_id, completed=True, now=None):
        ts = time.time() if now is None else float(now)
        with closing(self._connect()) as db, db:
            changed = db.execute(
                'UPDATE exams SET completed=?, updated=? WHERE id=?',
                (1 if completed else 0, ts, exam_id),
            ).rowcount
            if not changed:
                raise ValueError('Exam was not found.')

    def delete_exam(self, exam_id):
        with closing(self._connect()) as db, db:
            changed = db.execute('DELETE FROM exams WHERE id=?', (exam_id,)).rowcount
            if not changed:
                raise ValueError('Exam was not found.')

    def exam_readiness(self, exam, today=None, card_reviews=None):
        today = today or dt.datetime.now(TZ).date()
        exam_day = dt.date.fromisoformat(exam['exam_date'])
        days_left = (exam_day - today).days
        if days_left < 0:
            urgency = 'past'
        elif days_left <= 3:
            urgency = 'critical'
        elif days_left <= 7:
            urgency = 'soon'
        else:
            urgency = 'upcoming'

        course = exam.get('course', '')
        weight_pct = exam.get('weight_pct')
        current_percent = None
        current_letter = None
        gpa_db = self.root / 'gpa_tracker.sqlite3'
        if gpa_db.exists():
            try:
                from annie.gpa_tracker import GpaStore
                gstore = GpaStore(gpa_db)
                for c in gstore.courses():
                    if _course_matches(c['name'], course):
                        summary = gstore.summary(c['id'])
                        current_percent = summary.get('current_percent')
                        current_letter = summary.get('current_letter')
                        if weight_pct is None:
                            for item in summary.get('items', ()):
                                if exam['title'].casefold() in item['name'].casefold() or item['name'].casefold() in exam['title'].casefold():
                                    weight_pct = item['weight']
                                    break
                        break
            except Exception:
                pass

        try:
            from annie.flashcard_review import CardReviews
            cr = card_reviews or CardReviews(self.root)
            mastery = cr.course_mastery(course)
        except Exception:
            mastery = {'total': 0, 'due': 0, 'mastered': 0, 'mastery_pct': 0, 'deck_ids': []}

        open_mistakes = 0
        resolved_mistakes = 0
        for m in self.list_mistakes():
            if _course_matches(m.get('course', ''), course):
                if m.get('status') == 'open':
                    open_mistakes += 1
                else:
                    resolved_mistakes += 1

        signals = []
        if mastery['total'] > 0:
            signals.append((mastery['mastery_pct'], 0.50))
        if open_mistakes + resolved_mistakes > 0:
            mistake_pct = 100.0 * resolved_mistakes / (open_mistakes + resolved_mistakes)
            signals.append((mistake_pct, 0.25))
        if current_percent is not None:
            signals.append((float(current_percent), 0.25))

        if signals:
            w_sum = sum(w for _, w in signals)
            readiness_pct = round(sum(val * w for val, w in signals) / w_sum)
        else:
            readiness_pct = 0

        return {
            'days_left': days_left,
            'urgency': urgency,
            'weight_pct': weight_pct,
            'current_percent': current_percent,
            'current_letter': current_letter,
            'cards_total': mastery['total'],
            'cards_due': mastery['due'],
            'cards_mastered': mastery['mastered'],
            'mastery_pct': mastery['mastery_pct'],
            'deck_ids': mastery['deck_ids'],
            'open_mistakes': open_mistakes,
            'resolved_mistakes': resolved_mistakes,
            'readiness_pct': max(0, min(100, readiness_pct)),
        }

    # ── Mistake Notebook ─────────────────────────────────────

    def list_mistakes(self, course=None, status=None):
        with closing(self._connect()) as db:
            rows = [dict(r) for r in db.execute(
                '''SELECT * FROM mistakes
                   ORDER BY CASE WHEN status='open' THEN 0 ELSE 1 END,
                            CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                            updated DESC'''
            )]
        if status in ('open', 'resolved'):
            rows = [r for r in rows if r['status'] == status]
        if course and course.strip():
            rows = [r for r in rows if _course_matches(r.get('course', ''), course)]
        return rows

    def add_mistake(self, course, topic, problem, what_went_wrong, correct_approach, source='', severity='medium', now=None):
        course = _clean_short(course, 100)
        topic = _clean_short(topic, 120)
        problem = _clean_required(problem, 'the problem or question', 3000)
        what_went_wrong = _clean_required(what_went_wrong, 'what went wrong', 2000)
        correct_approach = _clean_required(correct_approach, 'the correct approach or rule', 3000)
        source = _clean_short(source, 120)
        sev = severity if severity in SEVERITIES else 'medium'
        ts = time.time() if now is None else float(now)
        mid = uuid.uuid4().hex
        with closing(self._connect()) as db, db:
            db.execute(
                '''INSERT INTO mistakes
                   (id, course, topic, problem, what_went_wrong, correct_approach, source, severity, status, flashcard_id, created, updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', '', ?, ?)''',
                (mid, course, topic, problem, what_went_wrong, correct_approach, source, sev, ts, ts),
            )
            return dict(db.execute('SELECT * FROM mistakes WHERE id=?', (mid,)).fetchone())

    def update_mistake(self, mistake_id, course, topic, problem, what_went_wrong, correct_approach, source='', severity='medium', now=None):
        course = _clean_short(course, 100)
        topic = _clean_short(topic, 120)
        problem = _clean_required(problem, 'the problem or question', 3000)
        what_went_wrong = _clean_required(what_went_wrong, 'what went wrong', 2000)
        correct_approach = _clean_required(correct_approach, 'the correct approach or rule', 3000)
        source = _clean_short(source, 120)
        sev = severity if severity in SEVERITIES else 'medium'
        ts = time.time() if now is None else float(now)
        with closing(self._connect()) as db, db:
            changed = db.execute(
                '''UPDATE mistakes SET course=?, topic=?, problem=?, what_went_wrong=?,
                   correct_approach=?, source=?, severity=?, updated=? WHERE id=?''',
                (course, topic, problem, what_went_wrong, correct_approach, source, sev, ts, mistake_id),
            ).rowcount
            if not changed:
                raise ValueError('Mistake entry was not found.')
            return dict(db.execute('SELECT * FROM mistakes WHERE id=?', (mistake_id,)).fetchone())

    def set_mistake_status(self, mistake_id, status='resolved', now=None):
        if status not in ('open', 'resolved'):
            raise ValueError('Invalid mistake status.')
        ts = time.time() if now is None else float(now)
        with closing(self._connect()) as db, db:
            changed = db.execute('UPDATE mistakes SET status=?, updated=? WHERE id=?', (status, ts, mistake_id)).rowcount
            if not changed:
                raise ValueError('Mistake entry was not found.')

    def delete_mistake(self, mistake_id):
        with closing(self._connect()) as db, db:
            changed = db.execute('DELETE FROM mistakes WHERE id=?', (mistake_id,)).rowcount
            if not changed:
                raise ValueError('Mistake entry was not found.')

    def convert_to_flashcard(self, mistake_id, card_reviews=None):
        from annie.flashcard_review import CardReviews
        cr = card_reviews or CardReviews(self.root)
        with closing(self._connect()) as db:
            row = db.execute('SELECT * FROM mistakes WHERE id=?', (mistake_id,)).fetchone()
            if not row:
                raise ValueError('Mistake entry was not found.')
            m = dict(row)

        existing_id = (m.get('flashcard_id') or '').strip()
        if existing_id:
            for c in cr.cards():
                if c['id'] == existing_id:
                    return c['deck_id'], existing_id

        course = m.get('course') or ''
        deck_name = f"{course} · Mistakes" if course else 'Mistake Notebook'
        deck = cr.get_or_create_deck(deck_name, course=course, description='Cards generated from logged mistakes')
        front = m['problem'] if not m['topic'] else f"[{m['topic']}] {m['problem']}"
        back = f"{m['correct_approach']}\n\nWatch out: {m['what_went_wrong']}"
        tags = ' '.join(p for p in ('mistake', m['topic'].replace(' ', '_')) if p)
        card = cr.add_card(deck['id'], front, back, hint=m['source'] or m['topic'], tags=tags)
        with closing(self._connect()) as db, db:
            db.execute('UPDATE mistakes SET flashcard_id=?, updated=? WHERE id=?', (card['id'], time.time(), mistake_id))
        return deck['id'], card['id']


def compute_activity_heatmap(root=None, weeks=16, today=None):
    """Aggregate daily study focus minutes, flashcard reviews, and routine completions."""
    root = Path(root or DATA_DIR)
    today = today or dt.datetime.now(TZ).date()
    # Align grid to Monday..Sunday weeks ending on the week containing `today`
    end_sunday = today + dt.timedelta(days=(6 - today.weekday()))
    start_monday = end_sunday - dt.timedelta(days=weeks * 7 - 1)
    start_ts = dt.datetime.combine(start_monday, dt.time(), TZ).timestamp()
    end_ts = dt.datetime.combine(today + dt.timedelta(days=1), dt.time(), TZ).timestamp()

    minutes_by_day = {}
    reviews_by_day = {}
    habits_by_day = {}
    total_reviews = 0
    passed_reviews = 0

    study_db = root / 'study_sessions.sqlite3'
    if study_db.exists():
        try:
            with closing(sqlite3.connect(str(study_db), timeout=5)) as db:
                now_ts = min(time.time(), end_ts)
                for started, ended in db.execute(
                    'SELECT started, ended FROM segments WHERE started < ? AND COALESCE(ended, ?) > ?',
                    (end_ts, now_ts, start_ts),
                ):
                    s = max(float(started), start_ts)
                    e = min(float(ended) if ended is not None else now_ts, end_ts)
                    if e <= s:
                        continue
                    cur_day = dt.datetime.fromtimestamp(s, TZ).date()
                    end_day = dt.datetime.fromtimestamp(max(s, e - 0.001), TZ).date()
                    while cur_day <= end_day:
                        d0 = max(s, dt.datetime.combine(cur_day, dt.time(), TZ).timestamp())
                        d1 = min(e, dt.datetime.combine(cur_day + dt.timedelta(days=1), dt.time(), TZ).timestamp())
                        if d1 > d0:
                            k = cur_day.isoformat()
                            minutes_by_day[k] = minutes_by_day.get(k, 0.0) + (d1 - d0) / 60.0
                        cur_day += dt.timedelta(days=1)
        except sqlite3.Error:
            pass

    cards_db = root / 'card-reviews.sqlite3'
    if cards_db.exists():
        try:
            with closing(sqlite3.connect(str(cards_db), timeout=5)) as db:
                for reviewed, rating in db.execute('SELECT reviewed, rating FROM card_reviews'):
                    total_reviews += 1
                    if int(rating) >= 2:
                        passed_reviews += 1
                    try:
                        rev_dt = dt.datetime.fromisoformat(reviewed)
                        if rev_dt.tzinfo is None:
                            rev_dt = rev_dt.replace(tzinfo=dt.timezone.utc)
                        d = rev_dt.astimezone(TZ).date()
                    except ValueError:
                        continue
                    if start_monday <= d <= today:
                        k = d.isoformat()
                        reviews_by_day[k] = reviews_by_day.get(k, 0) + 1
        except sqlite3.Error:
            pass

    habits_db = root / 'habits.sqlite3'
    if habits_db.exists():
        try:
            with closing(sqlite3.connect(str(habits_db), timeout=5)) as db:
                for day_str, val in db.execute(
                    'SELECT day, value FROM habit_logs WHERE day >= ? AND day <= ? AND value > 0',
                    (start_monday.isoformat(), today.isoformat()),
                ):
                    habits_by_day[day_str] = habits_by_day.get(day_str, 0) + 1
        except sqlite3.Error:
            pass

    cells = []
    week_start = today - dt.timedelta(days=today.weekday())
    week_minutes = 0.0
    week_reviews = 0
    active_days = 0
    best_streak = 0
    running_streak = 0

    day_cursor = start_monday
    while day_cursor <= end_sunday:
        is_future = day_cursor > today
        k = day_cursor.isoformat()
        mins = round(minutes_by_day.get(k, 0.0)) if not is_future else 0
        revs = int(reviews_by_day.get(k, 0)) if not is_future else 0
        habs = int(habits_by_day.get(k, 0)) if not is_future else 0
        points = (minutes_by_day.get(k, 0.0) / 15.0) + (revs / 8.0) + (habs * 0.75)
        if is_future or points <= 0:
            lvl = 0
        elif points <= 1.0:
            lvl = 1
        elif points <= 3.0:
            lvl = 2
        elif points <= 6.0:
            lvl = 3
        else:
            lvl = 4

        if not is_future:
            if lvl > 0:
                active_days += 1
                running_streak += 1
                best_streak = max(best_streak, running_streak)
            else:
                running_streak = 0
            if day_cursor >= week_start:
                week_minutes += minutes_by_day.get(k, 0.0)
                week_reviews += revs

        cells.append({
            'date': k,
            'minutes': mins,
            'reviews': revs,
            'habits': habs,
            'level': lvl,
            'is_future': is_future,
        })
        day_cursor += dt.timedelta(days=1)

    cell_by_date = {c['date']: c for c in cells if not c['is_future']}
    current_streak = 0
    anchor = today if cell_by_date.get(today.isoformat(), {}).get('level', 0) > 0 else today - dt.timedelta(days=1)
    while cell_by_date.get(anchor.isoformat(), {}).get('level', 0) > 0:
        current_streak += 1
        anchor -= dt.timedelta(days=1)

    today_cell = cell_by_date.get(today.isoformat(), {})
    return {
        'weeks': weeks,
        'today': today.isoformat(),
        'cells': cells,
        'current_streak': current_streak,
        'best_streak': best_streak,
        'active_days': active_days,
        'today_minutes': today_cell.get('minutes', 0),
        'today_reviews': today_cell.get('reviews', 0),
        'week_minutes': round(week_minutes),
        'week_reviews': week_reviews,
        'total_reviews': total_reviews,
        'retention_pct': round(100 * passed_reviews / total_reviews) if total_reviews else 100,
    }
