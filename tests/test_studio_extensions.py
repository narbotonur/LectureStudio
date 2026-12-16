"""Cross-feature regression checks using synthetic course and statement data."""
import datetime as dt
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PyQt5.QtCore import QDate, Qt
from PyQt5.QtWidgets import QApplication
from pypdf import PdfWriter

from annie.activity_tracking import ActivityStore, AppSampler
from annie.course_practice import make_quiz
from annie.deadlines import DeadlineStore, TZ
from annie.gui.course_practice import CoursePracticeDialog
from annie.gui.lecture_ink import AnnotationDialog
from annie.gui.personal_budget import BudgetDialog
from annie.lecture_archive import save_transcript
from annie.lecture_ink import COLORS, InkStore
from annie.personal_budget import BudgetStore, csv_table, money_cents, parse_transactions
from annie.phone_inbox import PhoneInbox, incoming_files
from annie.planner import LocalCalendarStore
from annie.schedule_export import export_calendar


class StudioExtensionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_quiz_rejects_mismatched_quotes_and_retains_source_label(self):
        lecture = save_transcript(self.root, [{'start': 64, 'end': 70,
                     'text': 'Euler circuits visit every edge exactly once.'}],
                     'Graph lecture', 'Discrete Math')
        note = self.root / 'Handout.txt'
        note.write_text('An isolated vertex has degree zero.', encoding='utf-8')

        def fake(prompt, provider):
            self.assertEqual(provider, 'ollama')
            self.assertIn('An isolated vertex has degree zero.', prompt)
            return json.dumps({'questions': [
                {'question': 'What is an Euler circuit?', 'answer': 'A circuit using every edge once.',
                 'passage': 1, 'quote': 'Euler circuits visit every edge exactly once.'},
                {'question': 'What degree is isolated?', 'answer': 'Zero.',
                 'passage': 1, 'quote': 'An isolated vertex has degree zero.'},
            ]})

        questions = make_quiz([lecture], [note], generate=fake)
        self.assertEqual(len(questions), 1)
        self.assertEqual(questions[0].source, 'Graph lecture · 1:04–1:10')
        dialog = CoursePracticeDialog(self.root, lecture.stem.removeprefix('lecture-'))
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.sources.item(0).checkState(), Qt.Checked)
        dialog._begin(questions)
        self.assertTrue(dialog.evidence.isHidden())
        dialog._reveal()
        self.assertIn(questions[0].quote, dialog.evidence.toPlainText())
        dialog._next(False)
        dialog._retry()
        self.assertEqual(dialog.question.text(), questions[0].prompt)

    def test_pdf_ink_is_copied_saved_and_revealed_on_seek(self):
        self.root.mkdir(exist_ok=True)
        source = self.root / 'slides.pdf'
        writer = PdfWriter()
        writer.add_blank_page(500, 300)
        writer.add_blank_page(700, 500)
        writer.write(source)
        identity = 'a' * 32
        store = InkStore(self.root, identity)
        copied = store.attach(store.load(), source)
        self.assertEqual(source.read_bytes(), copied.read_bytes())
        source.unlink()
        position = [4]
        dialog = AnnotationDialog(self.root, identity, lambda: 8, lambda: position[0],
                                  lambda value: position.__setitem__(0, value), lambda: None)
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.canvas.image.isNull())
        dialog._display(1)
        self.assertEqual(dialog.page_label.text(), '2 / 2')
        dialog._add([[.1, .2], [.2, .3]])
        self.assertEqual(store.load()['strokes'][0]['color'], COLORS[0])
        self.assertEqual(store.load()['strokes'][0]['time'], 8)
        dialog.follow.setChecked(True)
        self.assertEqual(dialog.canvas.strokes, [])
        dialog._jump()
        self.assertEqual(position[0], 8)
        self.assertEqual(len(dialog.canvas.strokes), 1)

    def test_calendar_exports_only_open_deadlines_with_valid_folding_and_utc(self):
        week = dt.date(2026, 11, 23)
        start = dt.datetime.combine(week, dt.time(9), TZ)
        calendar = LocalCalendarStore(self.root)
        calendar.save(title='Дискретная математика ' * 5, location='A; 101',
                      start=start, end=start + dt.timedelta(hours=1))
        deadlines = DeadlineStore(self.root)
        deadlines.create('HW, 5', 'Math', (start + dt.timedelta(days=1)).isoformat())
        closed = deadlines.create('Done', 'Math', (start + dt.timedelta(days=2)).isoformat())
        deadlines.set_status(closed['id'], 'done')
        data, count = export_calendar(self.root, week)
        self.assertEqual(count, 2)
        self.assertTrue(all(len(line) <= 75 for line in data.split(b'\r\n')))
        self.assertIn(b'DTSTART:20261123T040000Z', data)
        self.assertIn(b'SUMMARY:Due: Math', data)
        self.assertIn(b'HW\\, 5', data)
        self.assertNotIn(b'Done', data)

    def test_inbox_upload_and_access_controls_over_http(self):
        receiver = PhoneInbox(self.root, '127.0.0.1', test_loopback=True)
        try:
            with urlopen(receiver.url, timeout=5) as result:
                self.assertIn(b'Send to Lecture Studio', result.read())
            with self.assertRaises(HTTPError) as missing:
                urlopen(receiver.origin + '/wrong/', timeout=5)
            self.assertEqual(missing.exception.code, 404)
            self.addCleanup(missing.exception.close)
            endpoint = receiver.url + 'upload'
            body = b'First lecture notes'
            headers = {'Origin': 'http://elsewhere.local', 'Content-Type': 'application/octet-stream',
                       'X-File-Name': '..%2Flecture.txt'}
            with self.assertRaises(HTTPError) as denied:
                urlopen(Request(endpoint, data=body, headers=headers), timeout=5)
            self.assertEqual(denied.exception.code, 403)
            self.addCleanup(denied.exception.close)
            headers['Origin'] = receiver.origin
            with urlopen(Request(endpoint, data=body, headers=headers), timeout=5) as received:
                self.assertEqual(received.status, 201)
            (path,) = incoming_files(self.root)
            self.assertEqual(path.read_bytes(), body)
            self.assertEqual(path.parent.parent, self.root / 'phone-inbox')
        finally:
            receiver.stop()
        self.assertEqual(receiver.remaining(), 0)

    def test_activity_skips_idle_app_switches_and_suspended_intervals(self):
        store = ActivityStore(self.root)
        self.assertFalse(store.enabled())
        store.set_enabled(True)
        self.assertTrue(ActivityStore(self.root).enabled())
        foreground = iter(['reader', 'reader', '', 'notes', 'notes', 'notes'])
        sample = AppSampler(store, lambda: next(foreground))
        day = dt.date(2026, 11, 23)
        for point in (0, 10, 20, 30, 40, 1000):
            sample.tick(point=point, today=day)
        self.assertEqual(store.totals(day, day), [('notes', 10), ('reader', 10)])
        store.clear()
        self.assertEqual(store.totals(day, day), [])

    def test_budget_preserves_identical_rows_without_reimporting_and_displays_limits(self):
        csv = self.root / 'statement.csv'
        csv.write_text('Дата;Описание;Сумма\n23.11.2026;Bus;-500,75\n23.11.2026;Bus;-500,75\n',
                       encoding='utf-8')
        _, rows = csv_table(csv)
        transactions = parse_transactions(rows, (0, 1, 2), 'DMY', ',')
        self.assertEqual(transactions[0].cents, -50075)
        with self.assertRaises(ValueError):
            money_cents('500,75', '.')
        store = BudgetStore(self.root)
        self.assertEqual(store.import_transactions(transactions, 'KZT', 'Card'), 2)
        self.assertEqual(store.import_transactions(transactions, 'KZT', 'Card'), 0)
        entries = store.transactions('2026-11', 'KZT')
        self.assertEqual(len(entries), 2)
        for identity, *_ in entries:
            store.categorize(identity, 'Transport')
        store.set_limit('2026-11', 'KZT', 'Transport', 150_000)
        dialog = BudgetDialog(self.root)
        self.addCleanup(dialog.close)
        dialog.month.setDate(QDate(2026, 11, 1))
        self.assertEqual(dialog.categories.item(0, 0).text(), 'Transport')
        self.assertEqual(dialog.categories.item(0, 3).text(), '498.50')
