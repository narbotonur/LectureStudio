"""Task-based entry points, Calm Glass Home dashboard, and visual theme selector."""
import datetime as dt
from pathlib import Path
import sqlite3

from PyQt5.QtCore import QAbstractAnimation, QEasingCurve, QPointF, QRectF, QSize, QVariantAnimation, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (QBoxLayout, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFrame,
                             QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy,
                             QSpinBox, QVBoxLayout, QWidget)

from annie.gui.animations import GlassInteractiveFrame, animate_progress
from annie.gui.design import (MONO_FONT, STUDIO_THEME_LABELS, STUDIO_THEMES, UI_FONT, apply_theme,
                              button, current_palette, current_theme_name, label, role)


def _description(text):
    description = label(text, 'pageDescription')
    description.setWordWrap(True)
    return description


def _text_label(text, kind=''):
    lbl = label(text, kind)
    lbl.setTextFormat(Qt.PlainText)
    lbl.setWordWrap(True)
    return lbl


class StudioHome(QWidget):
    def __init__(self, record, import_audio, library, plan, study, phone_qr=None, review=None,
                 open_lecture=None, flashcards=None, insights=None):
        super().__init__()
        self._review_cb = review or plan
        self._open_lecture_cb = open_lecture
        self._plan_cb = plan
        self._study_cb = study
        self._flashcards_cb = flashcards or study
        self._insights_cb = insights or study
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 6, 12)
        layout.setSpacing(14)

        heading = QHBoxLayout()
        heading.setSpacing(8)
        heading.addWidget(label('Home & Today', 'title'), 1)
        if phone_qr is not None:
            self.phone_qr = button('Phone QR', phone_qr, 'quiet')
            self.phone_qr.setToolTip('Receive audio or slides from phone over Wi-Fi')
            heading.addWidget(self.phone_qr)
        self.guide = button('Quick guide', self._show_guide, 'quiet')
        heading.addWidget(self.guide)
        layout.addLayout(heading)

        lecture = role(QFrame(), 'homeLead')
        lead = QVBoxLayout(lecture)
        lead.setContentsMargins(20, 16, 20, 16)
        lead.setSpacing(8)
        self._date_eyebrow = label('', 'eyebrow')
        self._update_date_eyebrow()
        lead.addWidget(self._date_eyebrow)
        lead.addWidget(label('Your study day, in focus.', 'lectureTitle'))
        lead.addWidget(_description(
            'Record locally with faster-whisper, verify AI-extracted deadlines with exact audio quotes, '
            'and plan study blocks around classes and prayer times.'))
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.record = button('Set up recording', record, 'primary')
        self.record.setToolTip('Choose an audio source, then press Start recording')
        self.import_audio = button('Import audio…', import_audio)
        self.library = button('Open lecture library', library)
        self.flashcards_quick = button('Flashcards · 0 due', self._flashcards_cb, 'pillAccent')
        self.flashcards_quick.setCursor(Qt.PointingHandCursor)
        for action in (self.record, self.import_audio, self.library):
            actions.addWidget(action)
        actions.addWidget(self.flashcards_quick)
        actions.addStretch(1)
        lead.addLayout(actions)
        layout.addWidget(lecture)

        # Attention Strip: Pending review findings + Open deadlines / Today's plan
        self._attention_box = QBoxLayout(QBoxLayout.LeftToRight)
        self._attention_box.setSpacing(12)

        review_card = GlassInteractiveFrame(clickable=True, radius=15.0)
        role(review_card, 'attentionCard')
        review_card.clicked.connect(self._review_cb)
        r_row = QHBoxLayout(review_card)
        r_row.setContentsMargins(14, 12, 14, 12)
        r_row.setSpacing(10)
        self._pending_badge = role(QLabel('0'), 'attentionBadge')
        self._pending_badge.setAlignment(Qt.AlignCenter)
        self._pending_badge.setFixedSize(34, 34)
        r_row.addWidget(self._pending_badge)
        r_copy = QVBoxLayout()
        r_copy.setSpacing(2)
        self._pending_title = _text_label('Lecture findings awaiting review', 'section')
        self._pending_sub = _text_label('Check exact transcript quotes before adding', 'muted')
        r_copy.addWidget(self._pending_title)
        r_copy.addWidget(self._pending_sub)
        r_row.addLayout(r_copy, 1)
        r_row.addWidget(button('Review →', self._review_cb, 'quiet'))
        self._attention_box.addWidget(review_card, 1)

        plan_card = GlassInteractiveFrame(clickable=True, radius=15.0)
        role(plan_card, 'attentionCard')
        plan_card.clicked.connect(plan)
        p_row = QHBoxLayout(plan_card)
        p_row.setContentsMargins(14, 12, 14, 12)
        p_row.setSpacing(10)
        self._deadline_badge = role(QLabel('0'), 'attentionWarnBadge')
        self._deadline_badge.setAlignment(Qt.AlignCenter)
        self._deadline_badge.setFixedSize(34, 34)
        p_row.addWidget(self._deadline_badge)
        p_copy = QVBoxLayout()
        p_copy.setSpacing(2)
        self._deadline_title = _text_label('Schedule & open deadlines', 'section')
        self._deadline_sub = _text_label('Classes, protected prayer blocks & Campus Radar', 'muted')
        p_copy.addWidget(self._deadline_title)
        p_copy.addWidget(self._deadline_sub)
        p_row.addLayout(p_copy, 1)
        p_row.addWidget(button('Open →', plan, 'quiet'))
        self._attention_box.addWidget(plan_card, 1)
        layout.addLayout(self._attention_box)

        # Asymmetric 7 : 5 Workspace Grid (1-to-1 with HTML Home Dashboard)
        self._main_split = QBoxLayout(QBoxLayout.LeftToRight)
        self._main_split.setSpacing(14)

        left_col = QVBoxLayout()
        left_col.setSpacing(12)

        actions_card = role(QFrame(), 'toolGroup')
        actions_box = QVBoxLayout(actions_card)
        actions_box.setContentsMargins(16, 14, 16, 14)
        actions_box.setSpacing(10)
        act_head = QHBoxLayout()
        act_head.addWidget(label('Next study actions', 'section'), 1)
        act_head.addWidget(_text_label('Respects classes & prayer blocks', 'muted'))
        actions_box.addLayout(act_head)
        self._study_actions_box = QVBoxLayout()
        self._study_actions_box.setSpacing(8)
        actions_box.addLayout(self._study_actions_box)
        left_col.addWidget(actions_card)

        recent_card = role(QFrame(), 'toolGroup')
        recent_col = QVBoxLayout(recent_card)
        recent_col.setContentsMargins(16, 14, 16, 14)
        recent_col.setSpacing(8)
        recent_head = QHBoxLayout()
        recent_head.addWidget(label('Recent lectures', 'section'), 1)
        recent_head.addWidget(button('Open Library →', library, 'quiet'))
        recent_col.addLayout(recent_head)
        self._recent_box = QVBoxLayout()
        self._recent_box.setSpacing(4)
        recent_col.addLayout(self._recent_box)
        recent_col.addStretch(1)
        left_col.addWidget(recent_card, 1)

        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        timeline_card = role(QFrame(), 'toolGroup')
        tl_box = QVBoxLayout(timeline_card)
        tl_box.setContentsMargins(16, 14, 16, 14)
        tl_box.setSpacing(8)
        tl_head = QHBoxLayout()
        tl_head.addWidget(label("Today's timeline", 'section'), 1)
        tl_head.addWidget(button('Full week →', plan, 'quiet'))
        tl_box.addLayout(tl_head)
        self._timeline_box = QVBoxLayout()
        self._timeline_box.setSpacing(6)
        tl_box.addLayout(self._timeline_box)
        self._prayer_status_lbl = _text_label('Prayer schedule ready once cached.', 'muted')
        self._prayer_status_lbl.hide()
        tl_box.addWidget(self._prayer_status_lbl)
        right_col.addWidget(timeline_card)

        routines_card = role(QFrame(), 'toolGroup')
        rt_box = QVBoxLayout(routines_card)
        rt_box.setContentsMargins(16, 14, 16, 14)
        rt_box.setSpacing(8)
        rt_head = QHBoxLayout()
        rt_copy = QVBoxLayout()
        rt_copy.setSpacing(1)
        rt_copy.addWidget(label('Daily routines', 'section'))
        self._study_status_lbl = _text_label('Minimum met: 0 / 0', 'muted')
        rt_copy.addWidget(self._study_status_lbl)
        rt_head.addLayout(rt_copy, 1)
        rt_head.addWidget(button('Manage', study, 'quiet'))
        rt_box.addLayout(rt_head)
        self._routines_box = QVBoxLayout()
        self._routines_box.setSpacing(6)
        rt_box.addLayout(self._routines_box)
        rt_box.addStretch(1)
        right_col.addWidget(routines_card, 1)

        self._main_split.addLayout(left_col, 7)
        self._main_split.addLayout(right_col, 5)
        layout.addLayout(self._main_split, 1)
        layout.addStretch(1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        direction = QBoxLayout.TopToBottom if event.size().width() < 780 else QBoxLayout.LeftToRight
        if self._attention_box.direction() != direction:
            self._attention_box.setDirection(direction)
        if self._main_split.direction() != direction:
            self._main_split.setDirection(direction)

    @staticmethod
    def _clear_box(box):
        while box.count():
            item = box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _update_date_eyebrow(self):
        today = dt.datetime.now().strftime('%A, %d %B').upper()
        self._date_eyebrow.setText(f'{today} · LOCAL-FIRST WORKSPACE')

    def refresh_summary(self, data_dir):
        self._update_date_eyebrow()
        root = Path(data_dir)
        now = dt.datetime.now().astimezone()

        # Pending review findings + open deadlines
        pending_count = 0
        try:
            from annie.lecture_actions import ActionStore
            from annie.obligations import ObligationStore
            pending_count = len(ObligationStore(root).list_proposals('pending')) + len(ActionStore(root).list_actions('pending'))
        except (OSError, ValueError, sqlite3.Error):
            pending_count = 0
        self._pending_badge.setText(str(pending_count))
        self._pending_sub.setText(
            f'{pending_count} finding(s) awaiting quote verification' if pending_count
            else 'All lecture findings reviewed'
        )

        deadlines = []
        open_deadlines = 0
        next_due = ''
        next_deadline_row = None
        try:
            from annie.deadlines import DeadlineStore
            deadlines = DeadlineStore(root).load()
            rows = sorted((d for d in deadlines if d.get('status', 'open') == 'open'), key=lambda r: r.get('due_at', ''))
            open_deadlines = len(rows)
            if rows:
                next_deadline_row = rows[0]
                next_due = f"Next: {rows[0].get('title', 'Deadline')} ({rows[0].get('course') or 'Course'})"
        except (OSError, ValueError):
            open_deadlines = 0
        self._deadline_badge.setText(str(open_deadlines))
        self._deadline_sub.setText(next_due or 'Classes, protected prayer blocks & Campus Radar')

        try:
            from annie.flashcard_review import CardReviews
            due_n = sum(1 for _ in CardReviews(root).due())
            if due_n > 0:
                self.flashcards_quick.setText(f'Flashcards · {due_n} due')
                role(self.flashcards_quick, 'pillAccent')
            else:
                self.flashcards_quick.setText('Flashcards Studio')
                role(self.flashcards_quick, 'quiet')
            self.flashcards_quick.style().unpolish(self.flashcards_quick)
            self.flashcards_quick.style().polish(self.flashcards_quick)
        except Exception:
            pass

        # Next study actions (left col cards)
        self._clear_box(self._study_actions_box)
        suggestions = []
        try:
            from annie.daily_plan import DailyPlanStore, suggest_today
            from annie.gpa_tracker import GpaStore
            from annie.habits import HabitStore
            from annie.lecture_actions import ActionStore
            from annie.planner import LocalCalendarStore, PlannerStore
            gpa = GpaStore(root / 'gpa_tracker.sqlite3')
            courses = [gpa.summary(c['id']) for c in gpa.courses()]
            events = LocalCalendarStore(root).events(now - dt.timedelta(days=1), now + dt.timedelta(days=2))
            prayers = {}
            try:
                from annie.prayer_times import PrayerStore
                ps = PrayerStore(root)
                cache = ps.cache(ps.settings())
                day_entry = next((e for e in (cache or {}).get('days', []) if e.get('date') == now.date().isoformat()), {})
                prayers = day_entry.get('times', {})
            except Exception:
                pass
            suggestions, _ = suggest_today(
                courses, deadlines, ActionStore(root).approved_tasks(), events,
                prayers, PlannerStore(root).settings(), DailyPlanStore(root).decisions(),
                now, habits=HabitStore(root / 'habits.sqlite3').habits(),
            )
        except Exception:
            suggestions = []

        if not suggestions:
            empty_act = role(QFrame(), 'insetCard')
            eb = QVBoxLayout(empty_act)
            eb.setContentsMargins(12, 10, 12, 10)
            eb.setSpacing(6)
            eb.addWidget(_text_label('No pending study blocks yet.', 'section'))
            eb.addWidget(_text_label('Approve findings in Review or add a study block in Today to build your queue.', 'muted'))
            act_row = QHBoxLayout()
            act_row.addWidget(button('Open Today plan →', self._plan_cb, 'primary'))
            act_row.addWidget(button('Start focus timer', self._study_cb, 'quiet'))
            act_row.addStretch(1)
            eb.addLayout(act_row)
            self._study_actions_box.addWidget(empty_act)
        else:
            for item in suggestions[:3]:
                card = GlassInteractiveFrame(radius=12.0)
                role(card, 'insetCard')
                box = QVBoxLayout(card)
                box.setContentsMargins(12, 10, 12, 10)
                box.setSpacing(6)
                top = QHBoxLayout()
                top.setSpacing(6)
                course_txt = (item.get('course') or 'Study')[:18]
                top.addWidget(role(QLabel(course_txt), 'courseBadge'))
                when_txt = dt.datetime.fromisoformat(item['start']).strftime('%H:%M') if item.get('start') else 'Flexible'
                mins = int(item.get('minutes') or 25)
                tm_lbl = label(f'{when_txt} · {mins} min', 'muted')
                tm_lbl.setFont(QFont(MONO_FONT, 9))
                top.addWidget(tm_lbl)
                top.addStretch(1)
                accepted = item.get('status') == 'accepted'
                status_pill = role(QLabel('Planned today' if accepted else 'Suggested'), 'pillSuccess' if accepted else 'pillWarn')
                top.addWidget(status_pill)
                box.addLayout(top)
                box.addWidget(_text_label(item.get('title') or 'Study session', 'section'))
                if item.get('reason'):
                    box.addWidget(_text_label(item['reason'], 'muted'))
                btn_row = QHBoxLayout()
                btn_row.setSpacing(6)
                btn_row.addWidget(button(f'Start {mins}m timer' if accepted else 'Open in Plan',
                                         self._study_cb if accepted else self._plan_cb,
                                         'primary' if accepted else 'quiet'))
                btn_row.addStretch(1)
                box.addLayout(btn_row)
                self._study_actions_box.addWidget(card)

        # Recent lectures
        self._clear_box(self._recent_box)
        entries = []
        try:
            from itertools import islice
            from annie.lecture_archive import library_entries
            entries = sorted(
                islice(library_entries(root), 12),
                key=lambda item: item[0].stat().st_mtime,
                reverse=True,
            )[:3]
        except (OSError, ValueError):
            entries = []
        if not entries:
            self._recent_box.addWidget(_text_label('No saved lectures yet — record or import audio to start.', 'muted'))
        else:
            for path, doc in entries:
                title = doc.get('title') or doc.get('source_name') or path.stem
                course = doc.get('course') or ''
                date_str = doc.get('lecture_date') or ''
                count = len(doc.get('segments') or ())
                meta = ' · '.join(p for p in (course, date_str or f'{count} segs') if p)
                label_text = f'{title}   ({meta})' if meta else title
                btn = QPushButton(label_text.replace('&', '&&'))
                role(btn, 'commandRow')
                btn.setCursor(Qt.PointingHandCursor)
                if self._open_lecture_cb is not None:
                    btn.clicked.connect(lambda _=False, p=str(path): self._open_lecture_cb(p))
                self._recent_box.addWidget(btn)

        # Today's timeline (accent class + violet prayer + amber deadline cards)
        self._clear_box(self._timeline_box)
        tl_count = 0
        try:
            from annie.planner import LocalCalendarStore, _event_interval
            evs = LocalCalendarStore(root).events(now - dt.timedelta(hours=2), now + dt.timedelta(hours=18))
            for ev in evs[:2]:
                interval = _event_interval(ev)
                if not interval:
                    continue
                s0, e0 = interval
                if s0.date() != now.date():
                    continue
                mins = max(1, int((e0 - s0).total_seconds() // 60))
                self._add_timeline_row('timelineAccent', f'{s0:%H:%M}', ev.get('summary') or 'Lecture',
                                       f"{ev.get('location') or 'Local schedule'} · {mins} min", 'accent')
                tl_count += 1
        except Exception:
            pass

        try:
            from annie.prayer_times import NAMES, PrayerStore, next_prayer
            store = PrayerStore(root)
            settings = store.settings()
            data = store.cache(settings)
            upcoming = next_prayer(data) if data else None
            if upcoming:
                when, name = upcoming
                ru = NAMES.get(name, name)
                city = settings.city.split(',', 1)[0].strip() or ''
                loc = f' · {city}' if city else ''
                self._prayer_status_lbl.setText(f'Protected block: {ru} at {when:%H:%M}{loc}')
                self._add_timeline_row('timelinePrayer', f'{when:%H:%M}', f'{ru} · Protected prayer block',
                                       f'AlAdhan{loc}', 'prayer')
                tl_count += 1
            else:
                self._prayer_status_lbl.setText('Configure city in the Namaz widget to protect prayer blocks.')
        except (OSError, ValueError):
            self._prayer_status_lbl.setText('Configure city in the Namaz widget to protect prayer blocks.')

        if next_deadline_row is not None:
            try:
                due_dt = dt.datetime.fromisoformat(next_deadline_row['due_at']).astimezone(now.tzinfo)
                due_lbl = due_dt.strftime('%H:%M') if due_dt.date() == now.date() else due_dt.strftime('%d %b')
                self._add_timeline_row('timelineWarn', due_lbl, f"Due: {next_deadline_row.get('title', 'Deadline')}",
                                       next_deadline_row.get('course') or 'Open deadline', 'warn')
                tl_count += 1
            except (TypeError, ValueError, KeyError):
                pass
        try:
            from annie.student_hub import StudentHubStore
            exams = StudentHubStore(root).list_exams(include_completed=False)
            for ex in exams[:1]:
                ex_day = dt.date.fromisoformat(ex['exam_date'])
                days_left = (ex_day - now.date()).days
                if -1 <= days_left <= 14:
                    d_lbl = 'Today' if days_left == 0 else (f'{days_left}d' if days_left > 0 else 'Past')
                    self._add_timeline_row(
                        'timelineDanger' if days_left <= 3 else 'timelineWarn',
                        d_lbl,
                        f"{ex['course']} · {ex['title']}",
                        ex.get('location') or ex['exam_date'],
                        'danger' if days_left <= 3 else 'warn',
                    )
                    tl_count += 1
        except Exception:
            pass
        if tl_count == 0:
            self._timeline_box.addWidget(_text_label('Open Schedule or Namaz settings to populate today’s timeline.', 'muted'))

        # Daily routines progress snapshot + interactive quick-log
        self._clear_box(self._routines_box)
        try:
            from annie.habits import ANCHOR_LABELS, HabitStore
            h_store = HabitStore(root / 'habits.sqlite3')
            habits = h_store.week(now.date())['habits']
            done_today = 0
            for h in habits[:3]:
                val = float(h.get('values', {}).get(now.date(), 0.0))
                goal = max(1.0, float(h.get('ideal_target') or h.get('target') or 1.0))
                min_goal = float(h.get('minimum_target') or h.get('target') or 1.0)
                if val >= min_goal:
                    done_today += 1
                row_card = GlassInteractiveFrame(radius=12.0)
                role(row_card, 'insetCard')
                rb = QVBoxLayout(row_card)
                rb.setContentsMargins(10, 8, 10, 8)
                rb.setSpacing(5)
                top = QHBoxLayout()
                top.setSpacing(6)
                copy = QVBoxLayout()
                copy.setSpacing(1)
                copy.addWidget(_text_label(h.get('name', 'Routine'), 'section'))
                unit = (h.get('unit') or '').strip()
                raw_anchor = h.get('anchor') or ''
                anchor = ANCHOR_LABELS.get(raw_anchor, raw_anchor) or 'Any time'
                min_txt = f"{anchor} · min {min_goal:g}{(' ' + unit) if unit else ''}"
                copy.addWidget(_text_label(min_txt, 'muted'))
                top.addLayout(copy, 1)
                step = 1.0 if h.get('kind') == 'done' else (5.0 if h.get('kind') == 'minutes' else 1.0)
                step_lbl = '+Done' if h.get('kind') == 'done' else f'+{step:g}{(" " + unit) if unit else ""}'
                log_btn = role(QPushButton(step_lbl.replace('&', '&&')), 'chip')
                log_btn.setCursor(Qt.PointingHandCursor)
                hid = h['id']
                log_btn.clicked.connect(
                    lambda _=False, s=h_store, i=hid, d=now.date(), a=step, p=data_dir: (
                        s.increment_progress(i, d, a),
                        self.refresh_summary(p),
                    )
                )
                top.addWidget(log_btn)
                rb.addLayout(top)
                bar_row = QHBoxLayout()
                bar_row.setSpacing(8)
                bar = role(QProgressBar(), 'routineProgress')
                bar.setProperty('met', val >= min_goal)
                bar.setRange(0, 100)
                pct = min(100, int(round(100 * val / goal)))
                bar.setValue(pct)
                bar.setTextVisible(False)
                bar.setFixedHeight(5)
                bar_row.addWidget(bar, 1)
                bar_row.addWidget(_text_label(f'{val:g}/{goal:g}', 'muted'))
                rb.addLayout(bar_row)
                self._routines_box.addWidget(row_card)
            self._study_status_lbl.setText(
                f'Minimum met: {done_today} / {len(habits)}' if habits
                else 'Add morning/evening routines in Study -> Routines.'
            )
        except (OSError, ValueError, sqlite3.Error):
            self._study_status_lbl.setText('Daily routines tracked locally in Study.')

    def _add_timeline_row(self, card_role, time_txt, title_txt, sub_txt, col_key):
        pal = current_palette()
        row = role(QFrame(), card_role)
        hl = QHBoxLayout(row)
        hl.setContentsMargins(10, 8, 10, 8)
        hl.setSpacing(10)
        tm = QLabel(time_txt)
        tm.setFixedWidth(44)
        tm.setFont(QFont(MONO_FONT, 9, QFont.Bold))
        tm.setStyleSheet(f'color: {pal[col_key]}; background: transparent;')
        hl.addWidget(tm, 0, Qt.AlignTop)
        copy = QVBoxLayout()
        copy.setSpacing(1)
        copy.addWidget(_text_label(title_txt, 'section'))
        copy.addWidget(_text_label(sub_txt, 'muted'))
        hl.addLayout(copy, 1)
        self._timeline_box.addWidget(row)

    def _show_guide(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Your first lecture in Studio')
        dialog.resize(500, 350)
        body = QVBoxLayout(dialog)
        body.setContentsMargins(18, 16, 18, 14)
        body.setSpacing(9)
        body.addWidget(label('Your first lecture', 'title'))
        for title, detail in (
            ('Record or import', 'Choose Set up recording, then pick an audio source. To check it, '
             'open Test audio and choose Record test, then Play sample. Use Start recording and '
             'Stop recording for the lecture. If you already have a file, choose Import audio.'),
            ('Check the transcript', 'Click a timestamp to hear that passage. Use Edit text to fix '
             'words and Ctrl+F to find a phrase. Studio saves your edits with the lecture.'),
            ('Use your saved work', 'Open Notes to write or choose Create study notes. Open Flashcards '
             'to work with questions. Use Library to reopen the lecture later.'),
        ):
            body.addWidget(label(title, 'section'))
            body.addWidget(_description(detail))
        body.addStretch(1)
        actions = QDialogButtonBox(QDialogButtonBox.Close)
        actions.rejected.connect(dialog.reject)
        body.addWidget(actions)
        apply_theme(dialog)
        dialog.exec_()


class ThemeSwatchButton(QPushButton):
    """Visual Calm Glass theme selector card with live mini palette swatch and smooth hover."""
    def __init__(self, theme_key, title, subtitle, parent=None):
        super().__init__(parent)
        self.theme_key = theme_key
        self._title = title
        self._subtitle = subtitle
        self._hovered = False
        self._hover_t = 0.0
        self._hover_anim = None
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(58)
        self.setMinimumWidth(160)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName(title)

    def sizeHint(self):
        return QSize(210, 58)

    def _animate_hover(self, target):
        if self._hover_anim is not None:
            self._hover_anim.stop()
            self._hover_anim = None
        if self.testAttribute(Qt.WA_DontShowOnScreen) or not self.isVisible():
            self._hover_t = target
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setDuration(150)
        anim.setStartValue(self._hover_t)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(lambda v: (setattr(self, '_hover_t', float(v)), self.update()))
        anim.finished.connect(lambda: setattr(self, '_hover_anim', None))
        self._hover_anim = anim
        anim.start(QAbstractAnimation.DeleteWhenStopped)

    def enterEvent(self, event):
        self._hovered = True
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def paintEvent(self, _event):
        theme_pal = STUDIO_THEMES[self.theme_key]
        active_pal = current_palette()
        checked = self.isChecked()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)

        path = QPainterPath()
        path.addRoundedRect(rect, 12.0, 12.0)

        if checked:
            bg = QColor(active_pal['selection'])
            bg.setAlpha(210 if active_pal['light'] else 165)
            border = QColor(active_pal['accent'])
            pen_w = 1.6
        else:
            base = QColor(active_pal['input'])
            hov = QColor(active_pal['raised'])
            t = self._hover_t
            bg = QColor(
                int(base.red() + (hov.red() - base.red()) * t),
                int(base.green() + (hov.green() - base.green()) * t),
                int(base.blue() + (hov.blue() - base.blue()) * t),
                210 if active_pal['light'] else int(140 + 45 * t),
            )
            b_lo = QColor(active_pal['border'])
            b_hi = QColor(active_pal['border_hi'])
            border = QColor(
                int(b_lo.red() + (b_hi.red() - b_lo.red()) * t),
                int(b_lo.green() + (b_hi.green() - b_lo.green()) * t),
                int(b_lo.blue() + (b_hi.blue() - b_lo.blue()) * t),
            )
            pen_w = 1.0 + 0.3 * t

        p.fillPath(path, bg)
        p.setPen(QPen(border, pen_w))
        p.drawPath(path)

        # Mini theme preview square on left
        sw_rect = QRectF(rect.left() + 10.0, rect.center().y() - 15.0, 30.0, 30.0)
        sw_grad = QLinearGradient(sw_rect.topLeft(), sw_rect.bottomRight())
        c0, c1, c2 = theme_pal['bg_grad']
        sw_grad.setColorAt(0.0, QColor(c0))
        sw_grad.setColorAt(0.55, QColor(c1))
        sw_grad.setColorAt(1.0, QColor(c2))
        sw_path = QPainterPath()
        sw_path.addRoundedRect(sw_rect, 8.0, 8.0)
        p.fillPath(sw_path, sw_grad)
        p.setPen(QPen(QColor(theme_pal['border_hi']), 1.0))
        p.drawPath(sw_path)

        # Accent bloom dot inside preview swatch
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme_pal['accent_strong']))
        p.drawEllipse(QPointF(sw_rect.center().x(), sw_rect.center().y()), 5.5, 5.5)

        # Theme title + subtitle
        text_left = sw_rect.right() + 10.0
        text_right = rect.right() - (28.0 if checked else 12.0)
        text_w = max(40.0, text_right - text_left)
        p.setPen(QColor(active_pal['text']))
        p.setFont(QFont(UI_FONT, 10, QFont.DemiBold))
        p.drawText(QRectF(text_left, rect.top() + 10.0, text_w, 20.0), Qt.AlignVCenter | Qt.AlignLeft, self._title)

        p.setPen(QColor(active_pal['muted']))
        p.setFont(QFont(UI_FONT, 8))
        p.drawText(QRectF(text_left, rect.top() + 30.0, text_w, 16.0), Qt.AlignVCenter | Qt.AlignLeft, self._subtitle)

        if checked:
            p.setPen(QColor(active_pal['accent']))
            p.setFont(QFont(UI_FONT, 11, QFont.Bold))
            p.drawText(QRectF(rect.right() - 26.0, rect.top(), 18.0, rect.height()), Qt.AlignCenter, '✓')


class ThemePickerCard(QFrame):
    theme_selected = pyqtSignal(str)

    def __init__(self, active_theme=None, parent=None):
        super().__init__(parent)
        role(self, 'toolGroup')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(label('Appearance & Theme', 'section'))
        layout.addWidget(_description('Choose one of 4 Calm Glass themes — changes apply live across Lecture Studio.'))

        grid = QGridLayout()
        grid.setSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.theme_buttons = {}
        active = active_theme or current_theme_name()
        for idx, (key, title, _swatch) in enumerate(STUDIO_THEME_LABELS):
            sub = STUDIO_THEMES[key].get('subtitle', '')
            btn = ThemeSwatchButton(key, title, sub, self)
            btn.setChecked(key == active)
            btn.clicked.connect(lambda checked=False, t=key: self.theme_selected.emit(t))
            self.group.addButton(btn)
            self.theme_buttons[key] = btn
            grid.addWidget(btn, idx // 2, idx % 2)
        layout.addLayout(grid)

    def set_active_theme(self, theme_name):
        btn = self.theme_buttons.get(theme_name)
        if btn is not None:
            btn.setChecked(True)
        for b in self.theme_buttons.values():
            b.update()


class FloatingDockSettingsCard(QFrame):
    """Settings card to choose the floating dock layout (3) and harmonic icon pack (3) with live preview."""

    dock_style_changed = pyqtSignal(str)
    icon_style_changed = pyqtSignal(str)
    preview_dock_requested = pyqtSignal()

    def __init__(self, active_dock='velvet', active_icon='duotone', parent=None):
        super().__init__(parent)
        role(self, 'toolGroup')
        from annie.gui.studio_dock import DOCK_ICON_STYLES, DOCK_STYLES

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        head = QHBoxLayout()
        head_copy = QVBoxLayout()
        head_copy.setSpacing(2)
        head_copy.addWidget(label('Floating Dock & Portal Icons', 'section'))
        head_copy.addWidget(_description(
            'Choose the minimized companion layout and harmonic icon style — changes apply live.'
        ))
        head.addLayout(head_copy, 1)
        self.preview_btn = button('Preview floating dock', self.preview_dock_requested.emit, 'pillAccent')
        self.preview_btn.setFixedHeight(32)
        head.addWidget(self.preview_btn, 0, Qt.AlignTop)
        layout.addLayout(head)

        layout.addWidget(label('DOCK LAYOUT & MINIMIZED ORB', 'eyebrow'))
        self._dock_row = QBoxLayout(QBoxLayout.LeftToRight)
        self._dock_row.setSpacing(8)
        self.dock_group = QButtonGroup(self)
        self.dock_group.setExclusive(True)
        self.dock_style_buttons = {}
        for key, title, sub in DOCK_STYLES:
            btn = self._make_option_button(title, sub)
            btn.setChecked(key == active_dock)
            btn.clicked.connect(lambda _=False, k=key: self.dock_style_changed.emit(k))
            self.dock_group.addButton(btn)
            self.dock_style_buttons[key] = btn
            self._dock_row.addWidget(btn, 1)
        layout.addLayout(self._dock_row)

        layout.addWidget(label('HARMONIC PORTAL ICONS', 'eyebrow'))
        self._icon_row = QBoxLayout(QBoxLayout.LeftToRight)
        self._icon_row.setSpacing(8)
        self.icon_group = QButtonGroup(self)
        self.icon_group.setExclusive(True)
        self.dock_icon_buttons = {}
        self._icon_previews = {}
        for key, title, sub in DOCK_ICON_STYLES:
            btn, preview_lbls = self._make_icon_option_button(title, sub)
            btn.setChecked(key == active_icon)
            btn.clicked.connect(lambda _=False, k=key: self.icon_style_changed.emit(k))
            self.icon_group.addButton(btn)
            self.dock_icon_buttons[key] = btn
            self._icon_previews[key] = preview_lbls
            self._icon_row.addWidget(btn, 1)
        layout.addLayout(self._icon_row)
        self.refresh_icons()

    def _make_option_button(self, title, subtitle):
        btn = QPushButton()
        role(btn, 'themePill')
        btn.setCheckable(True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(58)
        btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        btn.setAccessibleName(title)
        col = QVBoxLayout(btn)
        col.setContentsMargins(12, 8, 12, 8)
        col.setSpacing(2)
        t_lbl = _text_label(title, 'section')
        s_lbl = _text_label(subtitle, 'muted')
        for w in (t_lbl, s_lbl):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
            col.addWidget(w)
        return btn

    def _make_icon_option_button(self, title, subtitle):
        btn = QPushButton()
        role(btn, 'themePill')
        btn.setCheckable(True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(74)
        btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        btn.setAccessibleName(title)
        col = QVBoxLayout(btn)
        col.setContentsMargins(12, 8, 12, 8)
        col.setSpacing(5)
        t_lbl = _text_label(title, 'section')
        t_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
        col.addWidget(t_lbl)
        strip = QHBoxLayout()
        strip.setSpacing(8)
        previews = {}
        for portal in ('Moodle', 'Registrar', 'MyNU', 'LibCal'):
            ic_lbl = QLabel()
            ic_lbl.setFixedSize(22, 22)
            ic_lbl.setAlignment(Qt.AlignCenter)
            ic_lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
            strip.addWidget(ic_lbl)
            previews[portal] = ic_lbl
        strip.addStretch(1)
        col.addLayout(strip)
        return btn, previews

    def refresh_icons(self):
        from annie.gui.studio_dock import portal_icon
        pal = current_palette()
        for style_key, lbl_map in self._icon_previews.items():
            for portal, lbl in lbl_map.items():
                lbl.setPixmap(portal_icon(portal, style_key, 20, pal).pixmap(20, 20))

    def set_active_dock_style(self, style_key):
        btn = self.dock_style_buttons.get(style_key)
        if btn is not None:
            btn.setChecked(True)

    def set_active_icon_style(self, style_key):
        btn = self.dock_icon_buttons.get(style_key)
        if btn is not None:
            btn.setChecked(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        d = QBoxLayout.TopToBottom if event.size().width() < 680 else QBoxLayout.LeftToRight
        if self._dock_row.direction() != d:
            self._dock_row.setDirection(d)
        if self._icon_row.direction() != d:
            self._icon_row.setDirection(d)


class NotificationsAndIntroCard(QFrame):
    """Settings controls & instant live previews for prayer alerts, event popups, and Bismillah intro."""

    settings_updated = pyqtSignal(bool, int, bool)
    preview_splash = pyqtSignal()
    preview_prayer = pyqtSignal()
    preview_event = pyqtSignal()

    def __init__(self, prayer_enabled=True, lead_minutes=10, splash_enabled=True, parent=None):
        super().__init__(parent)
        role(self, 'toolGroup')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(label('Reminders & Welcome Animation', 'section'))
        layout.addWidget(_description(
            'Receive Calm Glass wudu reminders before each obligatory prayer and greet your day with the Bismillah intro.'
        ))

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        self.prayer_reminder_check = QCheckBox('Remind before each prayer (wudu && preparation)')
        self.prayer_reminder_check.setChecked(bool(prayer_enabled))
        row1.addWidget(self.prayer_reminder_check, 1)
        row1.addWidget(label('Lead time:', 'muted'))
        self.prayer_lead_spin = QSpinBox()
        self.prayer_lead_spin.setRange(5, 30)
        self.prayer_lead_spin.setSuffix(' min')
        self.prayer_lead_spin.setValue(max(5, min(30, int(lead_minutes or 10))))
        self.prayer_lead_spin.setEnabled(bool(prayer_enabled))
        row1.addWidget(self.prayer_lead_spin)
        layout.addLayout(row1)

        self.splash_check = QCheckBox('Show "Say Bismillah to start your day" animation on startup')
        self.splash_check.setChecked(bool(splash_enabled))
        layout.addWidget(self.splash_check)

        self._previews_box = QBoxLayout(QBoxLayout.LeftToRight)
        self._previews_box.setSpacing(8)
        self.preview_splash_btn = button('Preview Bismillah intro', self.preview_splash.emit, 'quiet')
        self.preview_prayer_btn = button('Test prayer reminder', self.preview_prayer.emit, 'quiet')
        self.preview_event_btn = button('Test event notification', self.preview_event.emit, 'quiet')
        for b in (self.preview_splash_btn, self.preview_prayer_btn, self.preview_event_btn):
            self._previews_box.addWidget(b)
        self._previews_box.addStretch(1)
        layout.addLayout(self._previews_box)

        def _emit():
            self.prayer_lead_spin.setEnabled(self.prayer_reminder_check.isChecked())
            self.settings_updated.emit(
                self.prayer_reminder_check.isChecked(),
                self.prayer_lead_spin.value(),
                self.splash_check.isChecked(),
            )

        self.prayer_reminder_check.toggled.connect(lambda _v: _emit())
        self.prayer_lead_spin.valueChanged.connect(lambda _v: _emit())
        self.splash_check.toggled.connect(lambda _v: _emit())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        direction = QBoxLayout.TopToBottom if event.size().width() < 640 else QBoxLayout.LeftToRight
        if self._previews_box.direction() != direction:
            self._previews_box.setDirection(direction)


class SettingsOverviewGrid(QWidget):
    """Three Calm Glass snapshot cards in Settings matching the HTML overview row."""

    def __init__(self, data_dir, open_prayer_cb, open_activity_cb, open_budget_cb, parent=None):
        super().__init__(parent)
        self._box = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(12)

        # Card 1: Desktop Prayer Widget · Намаз
        c1 = GlassInteractiveFrame(radius=15.0)
        role(c1, 'toolGroup')
        b1 = QVBoxLayout(c1)
        b1.setContentsMargins(14, 12, 14, 12)
        b1.setSpacing(8)
        b1.addWidget(label('Desktop Prayer Widget · Намаз', 'section'))
        b1.addWidget(_description('Refined Glass desktop widget synced with Today’s protected prayer blocks.'))

        next_txt, city_txt = '● Намаз', 'Almaty'
        try:
            from annie.prayer_times import NAMES, PrayerStore, next_prayer
            genitive = {
                'Fajr': 'До Фаджра', 'Sunrise': 'До Восхода', 'Dhuhr': 'До Зухра',
                'Asr': 'До Асра', 'Maghrib': 'До Магриба', 'Isha': 'До Иша',
            }
            ps = PrayerStore(data_dir)
            s = ps.settings()
            city_txt = s.city.split(',', 1)[0].strip() or 'Almaty'
            d = ps.cache(s)
            nxt = next_prayer(d) if d else None
            if nxt:
                when, name = nxt
                next_txt = f'● {genitive.get(name, "До " + NAMES.get(name, name))} · {when:%H:%M}'
        except Exception:
            pass

        strip = role(QFrame(), 'prayerMini')
        sr = QHBoxLayout(strip)
        sr.setContentsMargins(10, 7, 10, 7)
        sr.addWidget(_text_label(next_txt, 'prayerMiniTitle'), 1)
        sr.addWidget(_text_label(city_txt, 'prayerMiniSub'))
        b1.addWidget(strip)
        b1.addStretch(1)
        open_p = button('Open prayer widget →', open_prayer_cb, 'quiet')
        open_p.setMinimumHeight(30)
        b1.addWidget(open_p)
        self._box.addWidget(c1, 1)

        # Card 2: Application Activity
        c2 = GlassInteractiveFrame(radius=15.0)
        role(c2, 'toolGroup')
        b2 = QVBoxLayout(c2)
        b2.setContentsMargins(14, 12, 14, 12)
        b2.setSpacing(8)
        b2.addWidget(label('Application Activity', 'section'))
        b2.addWidget(_description('Local foreground app focus & study window activity while Studio is open.'))
        b2.addStretch(1)
        open_a = button('Inspect activity →', open_activity_cb, 'quiet')
        open_a.setMinimumHeight(30)
        b2.addWidget(open_a)
        self._box.addWidget(c2, 1)

        # Card 3: Personal Budget
        c3 = GlassInteractiveFrame(radius=15.0)
        role(c3, 'toolGroup')
        b3 = QVBoxLayout(c3)
        b3.setContentsMargins(14, 12, 14, 12)
        b3.setSpacing(8)
        b3.addWidget(label('Personal Budget', 'section'))
        b3.addWidget(_description('Monthly KZT snapshot and imported bank CSV statements — stored strictly on disk.'))
        b3.addStretch(1)
        open_b = button('Open budget →', open_budget_cb, 'quiet')
        open_b.setMinimumHeight(30)
        b3.addWidget(open_b)
        self._box.addWidget(c3, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        d = QBoxLayout.TopToBottom if event.size().width() < 700 else QBoxLayout.LeftToRight
        if self._box.direction() != d:
            self._box.setDirection(d)


class StudioCommands(QWidget):
    def __init__(self, title, description, groups, top_widget=None):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 6, 12)
        layout.setSpacing(12)
        layout.addWidget(label(title, 'title'))
        layout.addWidget(_description(description))
        self.top_widget = top_widget
        self.theme_buttons = getattr(top_widget, 'theme_buttons', {}) if top_widget is not None else {}
        self.dock_style_buttons = getattr(top_widget, 'dock_style_buttons', {}) if top_widget is not None else {}
        self.dock_icon_buttons = getattr(top_widget, 'dock_icon_buttons', {}) if top_widget is not None else {}
        if top_widget is not None:
            layout.addWidget(top_widget)

        grid = QGridLayout()
        grid.setSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.commands = {}
        for index, (heading, actions) in enumerate(groups):
            panel = role(QFrame(), 'toolGroup')
            section = QVBoxLayout(panel)
            section.setContentsMargins(12, 12, 12, 10)
            section.setSpacing(3)
            section.addWidget(label(heading, 'section'))
            for text, callback in actions:
                if isinstance(callback, QPushButton):
                    action = callback
                else:
                    action = QPushButton(text)
                    action.clicked.connect(callback)
                role(action, 'commandRow')
                section.addWidget(action)
                self.commands[text] = action
            section.addStretch(1)
            grid.addWidget(panel, index // 2, index % 2)
        layout.addLayout(grid)
        layout.addStretch(1)
