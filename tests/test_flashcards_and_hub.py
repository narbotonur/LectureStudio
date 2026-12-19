"""Tests for Flashcards Studio (making, Cloze, FSRS, Quiz, Type-Answer) and Student Hub."""
import datetime as dt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PyQt5.QtCore import QCoreApplication, QEvent, QSize
from PyQt5.QtWidgets import QApplication

from annie.flashcard_review import (
    CardReviews,
    TZ,
    cloze_answer_text,
    is_cloze_text,
    render_cloze_back,
    render_cloze_front,
)
from annie.gpa_tracker import GpaStore
from annie.gui import meeting_window
from annie.gui.flashcards_studio import FlashcardsStudioPage
from annie.gui.student_hub import StudentHubPage
from annie.habits import HabitStore
from annie.lecture_archive import save_lecture, save_transcript
from annie.student_hub import StudentHubStore, compute_activity_heatmap
from annie.study_sessions import StudyStore


class FlashcardEngineTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = CardReviews(self.root)

    def test_cloze_helpers_and_custom_deck_crud(self):
        self.assertTrue(is_cloze_text('An {{c1::eigenvalue}} scales an eigenvector.'))
        self.assertEqual(
            render_cloze_front('Every {{c1::bounded::property}} monotone sequence {{c2::converges}}.'),
            'Every [ property ] monotone sequence [ … ].',
        )
        self.assertEqual(
            render_cloze_back('Every {{c1::bounded::property}} monotone sequence {{c2::converges}}.'),
            'Every [bounded] monotone sequence [converges].',
        )
        self.assertEqual(
            cloze_answer_text('Every {{c1::bounded::property}} monotone sequence {{c2::converges}}.'),
            'bounded · converges',
        )

        deck = self.store.create_deck('Linear Algebra', course='MATH 273', description='Eigenvalues')
        c1 = self.store.add_card(deck['id'], 'A square matrix is singular iff det(A) = {{c1::0}}.')
        self.assertEqual(c1['kind'], 'cloze')
        self.assertEqual(c1['back'], '0')
        c2 = self.store.add_card(deck['id'], 'What is the rank-nullity theorem?', 'dim(col A) + dim(null A) = n', hint='Dimensions sum')
        self.assertEqual(c2['kind'], 'basic')

        self.store.update_card(c2['id'], 'State Rank-Nullity', 'rank(A) + nullity(A) = n', hint='Count columns')
        cards = self.store.cards(deck_id=deck['id'])
        self.assertEqual(len(cards), 2)
        self.assertEqual(cards[1]['front'], 'State Rank-Nullity')

        tsv = self.store.export_deck_tsv(deck['id'])
        self.assertIn('State Rank-Nullity', tsv)
        deck2 = self.store.create_deck('Imported Deck', course='MATH 273')
        self.assertEqual(self.store.import_tsv(deck2['id'], tsv), 2)

        self.store.delete_card(c1['id'])
        self.assertEqual(len(self.store.cards(deck_id=deck['id'])), 1)
        self.store.delete_deck(deck2['id'])
        self.assertEqual(len([d for d in self.store.decks() if d['id'] == deck2['id']]), 0)

    def test_fsrs_preview_undo_quiz_typing_and_unification(self):
        lecture = save_transcript(self.root, [{'start': 0, 'end': 5, 'text': 'Graph intro'}], 'Graphs', 'CSCI 231')
        from annie.lecture_archive import load_transcript
        doc = load_transcript(lecture)
        doc['cards'] = 'What is BFS complexity?\tO(V + E)\tgraphs\n'
        save_lecture(self.root, doc)

        deck = self.store.create_deck('Algorithms', course='CSCI 231')
        card_a = self.store.add_card(deck['id'], 'What data structure does DFS use?', 'Stack')
        card_b = self.store.add_card(deck['id'], 'What is quicksort average complexity?', 'O(n log n)')
        self.store.add_card(deck['id'], 'What is binary search complexity?', 'O(log n)')

        now = dt.datetime(2026, 12, 17, 10, 0, tzinfo=dt.timezone.utc)
        all_cards = self.store.cards(now=now)
        self.assertEqual(len(all_cards), 4)  # 3 custom + 1 lecture

        previews = self.store.preview_intervals(card_a['id'], now=now)
        self.assertEqual(set(previews.keys()), {1, 2, 3, 4})

        # Snapshot + rate + restore undo
        snap = self.store.snapshot_card_state(card_a['id'])
        due_after = self.store.rate(card_a['id'], 3, now=now)
        self.assertGreater(due_after, now)
        self.assertNotIn(card_a['id'], {c['id'] for c in self.store.due(now=now)})

        self.store.restore_card_state(card_a['id'], snap)
        self.assertIn(card_a['id'], {c['id'] for c in self.store.due(now=now)})

        # Leech flagging after 3 Again ratings -> weak queue
        for i in range(3):
            self.store.rate(card_b['id'], 1, now=now + dt.timedelta(minutes=i + 1))
        weak = self.store.study_queue(mode='weak', now=now + dt.timedelta(minutes=10))
        self.assertEqual([c['id'] for c in weak], [card_b['id']])

        # Type-answer verification & MCQ options
        self.assertEqual(self.store.check_typed_answer('O(n log n)', 'o n log n')['verdict'], 'exact')
        self.assertEqual(self.store.check_typed_answer('O(n log n)', 'wrong answer')['verdict'], 'wrong')
        opts = self.store.mcq_options(self.store.cards(deck_id=deck['id'])[0], all_cards, count=4)
        self.assertEqual(len(opts), 4)
        self.assertIn('Stack', opts)


class StudentHubBackendTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cards = CardReviews(self.root)
        self.hub = StudentHubStore(self.root)

    def test_exam_readiness_mistake_conversion_and_heatmap(self):
        gpa = GpaStore(self.root / 'gpa_tracker.sqlite3')
        course = gpa.add_course('CSCI 231', 4.0, 90.0)
        gpa.add_assessment(course['id'], 'Quiz 1', 20.0, '90%')

        deck = self.cards.create_deck('CSCI 231 · Midterm', course='CSCI 231')
        c1 = self.cards.add_card(deck['id'], 'Time complexity of heapify?', 'O(n)')

        mistake = self.hub.add_mistake(
            'CSCI 231', 'Heaps', 'Build heap complexity',
            'Answered O(n log n)', 'Bottom-up heapify takes linear O(n) time.',
            source='Quiz 1', severity='high',
        )
        d_id, card_id = self.hub.convert_to_flashcard(mistake['id'], self.cards)
        self.assertTrue(card_id)
        # Idempotent second call must not create duplicate card
        d_id_2, card_id_2 = self.hub.convert_to_flashcard(mistake['id'], self.cards)
        self.assertEqual((d_id, card_id), (d_id_2, card_id_2))

        today = dt.date(2026, 12, 17)
        exam = self.hub.add_exam('CSCI 231', 'Midterm 2', (today + dt.timedelta(days=2)).isoformat(), '14:00', '7E.429', 30.0)
        readiness = self.hub.exam_readiness(exam, today=today, card_reviews=self.cards)
        self.assertEqual(readiness['days_left'], 2)
        self.assertEqual(readiness['urgency'], 'critical')
        self.assertEqual(readiness['cards_total'], 2)
        self.assertEqual(readiness['open_mistakes'], 1)
        self.assertGreater(readiness['readiness_pct'], 0)

        # Study sessions, reviews, and habits aggregate into heatmap & streak
        study = StudyStore(self.root / 'study_sessions.sqlite3')
        subj = study.add_subject('CSCI 231')
        yesterday_ts = dt.datetime.combine(today - dt.timedelta(days=1), dt.time(15, 0), TZ).timestamp()
        today_ts = dt.datetime.combine(today, dt.time(11, 0), TZ).timestamp()
        now_ts = dt.datetime.combine(today, dt.time(12, 0), TZ).timestamp()
        study.record_completed(subj['id'], yesterday_ts, 1800, now=now_ts)
        study.record_completed(subj['id'], today_ts, 1800, now=now_ts)

        habits = HabitStore(self.root / 'habits.sqlite3')
        h = habits.add('Daily problem solving', 'minutes', 20, now=now_ts)
        habits.set_progress(h['id'], today, 20, now=now_ts)

        rev_dt = dt.datetime.combine(today, dt.time(11, 30), TZ).astimezone(dt.timezone.utc)
        self.cards.rate(c1['id'], 4, now=rev_dt)

        heat = compute_activity_heatmap(self.root, weeks=8, today=today)
        self.assertEqual(heat['current_streak'], 2)
        self.assertEqual(heat['today_minutes'], 30)
        self.assertEqual(heat['today_reviews'], 1)
        self.assertEqual(heat['retention_pct'], 100)


class FlashcardsAndHubUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_flashcards_studio_making_and_all_solving_modes(self):
        page = FlashcardsStudioPage(self.root)
        self.addCleanup(page.close)

        deck = page.store.create_deck('Calculus II', course='MATH 162')
        page.reload(select_deck_id=deck['id'])

        # Quick composer adds Cloze card
        page.quick_front.setPlainText('Derivative of {{c1::sin(x)}} is cos(x).')
        page._quick_save_card()
        page.quick_front.setPlainText('Integral of 1/x dx')
        page.quick_back.setPlainText('ln|x| + C')
        page._quick_save_card()
        page.quick_front.setPlainText('Limit sin(x)/x as x->0')
        page.quick_back.setPlainText('1')
        page._quick_save_card()
        self.assertEqual(len(page.store.cards(deck_id=deck['id'])), 3)

        # 1. Flip (FSRS) + Undo
        page.start_study(deck['id'], mode='due', study_mode='flip')
        self.assertEqual(page.mode_stack.currentIndex(), 1)
        self.assertEqual(page.arena_stack.currentIndex(), 0)
        page._reveal_flip_answer()
        page._rate_and_advance(3)
        self.assertTrue(page.undo_btn.isEnabled())
        page._undo_last()
        self.assertEqual(len(list(page.store.due(deck_id=deck['id']))), 3)

        # 2. Type-Answer
        page.start_study(deck['id'], mode='cram', study_mode='type')
        self.assertEqual(page.arena_stack.currentIndex(), 1)
        page.type_input.setText('sin(x)')
        page._check_typed()
        self.assertFalse(page.type_feedback_box.isHidden())

        # 3. Quick Quiz MCQ
        page.start_study(deck['id'], mode='cram', study_mode='quiz')
        self.assertEqual(page.arena_stack.currentIndex(), 2)
        self.assertGreaterEqual(len(page.quiz_option_buttons), 3)
        page.quiz_option_buttons[0].click()
        self.assertFalse(page.quiz_next_btn.isHidden())
        page._exit_arena()
        self.assertEqual(page.mode_stack.currentIndex(), 0)

    def test_student_hub_ui_and_meeting_window_integration(self):
        hub = StudentHubPage(self.root)
        self.addCleanup(hub.close)
        hub.store.add_exam('PHYS 161', 'Midterm 1', dt.date.today().isoformat(), '10:00', '7E.220', 25.0)
        m = hub.store.add_mistake('PHYS 161', 'Kinematics', 'Projectile range max angle', 'Picked 30 deg', '45 degrees maximizes horizontal range on level ground.')
        hub._convert_mistake_to_card(m['id'])
        hub.reload()
        self.assertEqual(len(hub.card_reviews.cards()), 1)

        with patch.object(meeting_window, 'DATA_DIR', self.root), \
             patch.object(meeting_window.MeetingWindow, '_load_classes'), \
             patch('annie.updates.UpdateService.start_automatic'), \
             patch('annie.gui.study_timer.StudyTimerPage.sync_pending'), \
             patch('annie.platform_support.audio_sources', return_value=[('Default microphone', 'default')]), \
             patch('annie.calendar_service.is_connected', return_value=False):
            window = meeting_window.MeetingWindow()

            def _cleanup():
                window.close()
                window.deleteLater()
                QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
                self.app.processEvents()

            self.addCleanup(_cleanup)

            window._entrance_played = True
            window.show()
            window.resize(900, 660)

            # Verify Lecture Tab 2 tuple preview & inline rating work cleanly
            window.flashcards_area.setPlainText('What is Gauss law?\tFlux = Q_enc / eps_0\tphys\n')
            window._switch_tab(2)
            self.assertIn('What is Gauss law?', window.flashcard_flip_btn.text())
            window._flip_flashcard_preview()
            self.assertIn('Flux = Q_enc / eps_0', window.flashcard_flip_btn.text())
            window._rate_inline_flashcard(3)

            window.resize(640, 500)
            self.app.processEvents()
            # Navigate to Flashcards Studio and Student Hub cleanly at compact size
            window.workspace_buttons[5].click()
            window.study_buttons[meeting_window.FLASHCARDS_PAGE].click()
            self.app.processEvents()
            self.assertEqual(window.stack.currentIndex(), meeting_window.FLASHCARDS_PAGE)
            self.assertEqual(window.size(), QSize(640, 500))
            canvas = window.layout().itemAt(0).widget()
            self.assertEqual(canvas.horizontalScrollBar().maximum(), 0)

            window.study_buttons[meeting_window.STUDENT_HUB_PAGE].click()
            self.app.processEvents()
            self.assertEqual(window.stack.currentIndex(), meeting_window.STUDENT_HUB_PAGE)
            self.assertEqual(canvas.horizontalScrollBar().maximum(), 0)
