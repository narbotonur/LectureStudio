"""Daily workflow assembled from local trackers and reviewed lecture actions."""
import datetime as dt
from pathlib import Path
import re
import sqlite3

from PyQt5.QtCore import QDateTime, Qt, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (QBoxLayout, QCheckBox, QDateTimeEdit, QDialog, QFormLayout, QFrame,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                             QSpinBox, QVBoxLayout, QWidget)

from annie.daily_plan import DailyPlanStore, suggest_today
from annie.gui.animations import GlassInteractiveFrame, animate_dialog_in
from annie.gui.design import MONO_FONT, apply_theme, current_palette, label, role
from annie.planner import TZ


def _plain(text, kind=''):
    lbl = label(text, kind)
    lbl.setTextFormat(Qt.PlainText)
    lbl.setWordWrap(True)
    lbl.setMinimumWidth(0)
    return lbl


class TodayPage(QWidget):
    navigate = pyqtSignal(int)
    study_requested = pyqtSignal(str)
    lab_requested = pyqtSignal(str)

    def __init__(self, parent=None, root=None):
        super().__init__(parent)
        self.events = []
        self.store = DailyPlanStore(root)
        self.root = root
        self.clock = lambda: dt.datetime.now(TZ)
        self._due_cards_btn = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 6, 4)
        layout.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label('Today', 'title'))
        self.date_label = label('', 'muted')
        titles.addWidget(self.date_label)
        top.addLayout(titles, 1)

        self._due_slot = QHBoxLayout()
        self._due_slot.setContentsMargins(0, 0, 0, 0)
        top.addLayout(self._due_slot)

        add = role(QPushButton('+ Add study block'), 'primary')
        add.setFixedHeight(36)
        add.setCursor(Qt.PointingHandCursor)
        add.clicked.connect(lambda: self._edit_block())
        top.addWidget(add)

        refresh = role(QPushButton('Refresh'), 'quiet')
        refresh.setFixedHeight(36)
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.reload)
        top.addWidget(refresh)
        layout.addLayout(top)

        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body_host = QWidget()
        body_host.setObjectName('homeContent')
        self.body = QVBoxLayout(body_host)
        self.body.setContentsMargins(0, 2, 2, 6)
        self.body.setSpacing(14)
        scroll.setWidget(body_host)
        layout.addWidget(scroll, 1)

        self.feedback = label('', 'muted')
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        self.reload()

    def set_due_cards_button(self, btn):
        self._due_cards_btn = btn
        if btn is not None:
            role(btn, 'chip')
            btn.setFixedHeight(32)
            btn.setCursor(Qt.PointingHandCursor)
            self._due_slot.addWidget(btn)

    def set_events(self, events):
        self.events = list(events)
        self.reload()

    def _text(self, text, style=''):
        return _plain(text, style)

    def _clear_layout(self, box):
        while box.count():
            item = box.takeAt(0)
            if item.widget():
                w = item.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def reload(self):
        self._clear_layout(self.body)
        now = self.clock()
        self.date_label.setText(f'{now:%A, %d %B} · UTC+05')
        try:
            self._populate(now)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.feedback.setText(str(exc))
        self.body.addStretch(1)

    def _make_attention_card(self, badge_text, badge_role, title, subtitle, cta_text, cta_col_key, target_tab):
        pal = current_palette()
        card = GlassInteractiveFrame(clickable=True, radius=14.0)
        role(card, 'attentionCard')
        card.clicked.connect(lambda: self.navigate.emit(target_tab))
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 11, 14, 11)
        row.setSpacing(10)
        badge = role(QLabel(str(badge_text)), badge_role)
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(34, 34)
        row.addWidget(badge)
        copy = QVBoxLayout()
        copy.setSpacing(2)
        copy.addWidget(_plain(title, 'section'))
        copy.addWidget(_plain(subtitle, 'muted'))
        row.addLayout(copy, 1)
        cta = QLabel(cta_text)
        cta.setStyleSheet(f'color: {pal[cta_col_key]}; font-size: 12px; font-weight: 700; background: transparent;')
        row.addWidget(cta, 0, Qt.AlignVCenter)
        return card

    def _add_timeline_row(self, box, row_role, time_txt, title_txt, sub_txt, col_key):
        pal = current_palette()
        row = role(QFrame(), row_role)
        hl = QHBoxLayout(row)
        hl.setContentsMargins(11, 8, 11, 8)
        hl.setSpacing(10)
        tm = QLabel(time_txt)
        tm.setMinimumWidth(48)
        tm.setFont(QFont(MONO_FONT, 9, QFont.Bold))
        tm.setStyleSheet(f'color: {pal[col_key]}; background: transparent;')
        hl.addWidget(tm, 0, Qt.AlignTop)
        copy = QVBoxLayout()
        copy.setSpacing(1)
        copy.addWidget(_plain(title_txt, 'section'))
        copy.addWidget(_plain(sub_txt, 'muted'))
        hl.addLayout(copy, 1)
        box.addWidget(row)

    def _populate(self, now):
        from annie.campus_radar import RadarStore
        from annie.deadlines import DeadlineStore
        from annie.gpa_tracker import GpaStore
        from annie.gui.habit_tracker import CompactRoutineWidget
        from annie.habits import HabitStore
        from annie.lecture_actions import ActionStore
        from annie.obligations import ObligationStore
        from annie.paths import DATA_DIR
        from annie.planner import PlannerStore, _event_interval

        root = Path(self.root or DATA_DIR)
        radar = RadarStore(root)
        unread = len(radar.events(unread_only=True))
        obligations = ObligationStore(root)
        pending_count = len(obligations.list_proposals('pending')) + len(ActionStore(root).list_actions('pending'))

        # Attention strip (matches HTML top cards when items need attention)
        if pending_count or unread:
            self._attention_box = QBoxLayout(QBoxLayout.TopToBottom if self.width() < 760 else QBoxLayout.LeftToRight)
            self._attention_box.setSpacing(12)
            if pending_count:
                self._attention_box.addWidget(self._make_attention_card(
                    pending_count, 'attentionBadge',
                    f'{pending_count} finding(s) need review',
                    'Check transcript quotes and dates before scheduling',
                    'Review →', 'accent', 10,
                ), 1)
            if unread:
                self._attention_box.addWidget(self._make_attention_card(
                    '!', 'attentionWarnBadge',
                    f'Campus Radar · {unread} unreviewed change(s)',
                    'Coursework updates awaiting inspection',
                    'Inspect →', 'warn', 12,
                ), 1)
            self.body.addLayout(self._attention_box)
        else:
            self._attention_box = None

        # Asymmetric 7 : 5 Grid
        self._main_split = QBoxLayout(QBoxLayout.TopToBottom if self.width() < 780 else QBoxLayout.LeftToRight)
        self._main_split.setSpacing(14)

        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        act_head = QHBoxLayout()
        act_head.addWidget(label('Your next study actions', 'section'), 1)
        act_head.addWidget(_plain('Respects classes & prayer blocks', 'muted'))
        left_col.addLayout(act_head)

        deadlines = DeadlineStore(root).load()
        actions = ActionStore(root)
        gpa = GpaStore(root / 'gpa_tracker.sqlite3')
        courses = [gpa.summary(item['id']) for item in gpa.courses()]
        prayers = {}
        prayer_source = ''
        try:
            from annie.prayer_times import PrayerStore
            prayer_store = PrayerStore(root)
            cache = prayer_store.cache(prayer_store.settings())
            day = next((entry for entry in (cache or {}).get('days', [])
                        if entry.get('date') == now.date().isoformat()), {})
            prayers = day.get('times', {})
            if prayers:
                fetched = (cache.get('fetched_at') or '')[:10]
                provider = cache.get('source') or 'Prayer calendar'
                prayer_source = f"{provider} · {day['date']}" + (f' · cached {fetched}' if fetched else '')
        except (TypeError, AttributeError, ValueError):
            pass

        suggestions, warnings = suggest_today(
            courses, deadlines, actions.approved_tasks(), self.events,
            prayers, PlannerStore(root).settings(), self.store.decisions(), now,
            habits=HabitStore(root / 'habits.sqlite3').habits(),
        )

        for item in suggestions:
            card = GlassInteractiveFrame(radius=14.0)
            role(card, 'panel')
            box = QVBoxLayout(card)
            box.setContentsMargins(15, 13, 15, 13)
            box.setSpacing(8)

            meta_row = QHBoxLayout()
            meta_row.setSpacing(8)
            course_badge = role(QLabel((item.get('course') or 'Study')[:20]), 'courseBadge')
            meta_row.addWidget(course_badge)

            when = dt.datetime.fromisoformat(item['start']).strftime('%H:%M') if item.get('start') else 'Choose a time'
            tm_lbl = label(f"{when} · {item['minutes']} min", 'muted')
            tm_lbl.setFont(QFont(MONO_FONT, 9))
            meta_row.addWidget(tm_lbl)
            if item.get('pinned'):
                meta_row.addWidget(role(QLabel('Pinned'), 'pillAccent'))
            meta_row.addStretch(1)
            is_planned = item['status'] != 'suggested'
            meta_row.addWidget(role(QLabel('Planned today' if is_planned else 'Suggested'),
                                    'pillSuccess' if is_planned else 'pillWarn'))
            box.addLayout(meta_row)

            box.addWidget(self._text(item['title'], 'section'))
            if item.get('reason'):
                box.addWidget(self._text(item['reason'], 'muted'))
            if item.get('conflict'):
                callout = role(QFrame(), 'warnCallout')
                cb = QHBoxLayout(callout)
                cb.setContentsMargins(10, 7, 10, 7)
                cb.addWidget(_plain(item['conflict'], 'muted'))
                box.addWidget(callout)

            buttons = QHBoxLayout()
            buttons.setSpacing(7)
            if item['status'] == 'suggested':
                accept = role(QPushButton('Add to today'), 'primary')
                accept.setFixedHeight(31)
                accept.clicked.connect(lambda checked=False, value=item: self._decide(value, 'accepted'))
                buttons.addWidget(accept)
            else:
                start = role(QPushButton('Start studying'), 'primary')
                start.setFixedHeight(31)
                start.clicked.connect(lambda checked=False, value=item: self.study_requested.emit(value['course'] or value['title']))
                buttons.addWidget(start)
                done = role(QPushButton('Done'), 'chip')
                done.setFixedHeight(31)
                done.clicked.connect(lambda checked=False, value=item: self._complete(value))
                buttons.addWidget(done)

            move = role(QPushButton('Edit / move'), 'chip')
            move.setFixedHeight(31)
            move.clicked.connect(lambda checked=False, value=item: self._edit_block(value))
            buttons.addWidget(move)

            if item.get('action_id') and re.search(r'\bbfs\b|breadth[ -]first', item['title'] + ' ' + item['reason'], re.I):
                lab = role(QPushButton('Open executable lab'), 'chip')
                lab.setFixedHeight(31)
                lab.clicked.connect(lambda checked=False, identity=item['action_id']: self.lab_requested.emit(identity))
                buttons.addWidget(lab)

            skip = role(QPushButton('Skip'), 'quiet')
            skip.setFixedHeight(31)
            skip.clicked.connect(lambda checked=False, value=item: self._decide(value, 'skipped'))
            buttons.addWidget(skip)
            buttons.addStretch(1)
            box.addLayout(buttons)
            left_col.addWidget(card)

        if not suggestions:
            empty = role(QFrame(), 'panel')
            eb = QVBoxLayout(empty)
            eb.setContentsMargins(16, 16, 16, 16)
            eb.setSpacing(6)
            eb.addWidget(_plain('Ready for a focused study block', 'section'))
            eb.addWidget(self._text(
                'No additional study block fits today. Use Review to keep track of approved lecture actions.'
                if actions.approved_tasks() or courses else
                'Approve a lecture action in Review, add a course in Courses & GPA, or create a manual block above.',
                'muted',
            ))
            act_r = QHBoxLayout()
            add_now = role(QPushButton('+ Add study block'), 'primary')
            add_now.setFixedHeight(32)
            add_now.clicked.connect(lambda: self._edit_block())
            open_rev = role(QPushButton('Open Review →'), 'chip')
            open_rev.setFixedHeight(32)
            open_rev.clicked.connect(lambda: self.navigate.emit(10))
            act_r.addWidget(add_now)
            act_r.addWidget(open_rev)
            act_r.addStretch(1)
            eb.addLayout(act_r)
            left_col.addWidget(empty)

        closed = {item.get('origin_assignment_id') or item['id'] for item in deadlines
                  if item.get('status', 'open') != 'open'}
        live_actions = {item['id'] for item in actions.approved_tasks()}
        missed = [item for item in self.store.missed(now.date())
                  if item.get('deadline_id') not in closed
                  and (not item.get('action_id') or item['action_id'] in live_actions)]
        if missed:
            miss_card = role(QFrame(), 'toolGroup')
            mc_box = QVBoxLayout(miss_card)
            mc_box.setContentsMargins(15, 13, 15, 13)
            mc_box.setSpacing(8)
            mc_box.addWidget(label('Unfinished plans', 'section'))
            for item in missed:
                row = role(QFrame(), 'insetCard')
                rl = QHBoxLayout(row)
                rl.setContentsMargins(10, 8, 10, 8)
                rl.setSpacing(8)
                copy = QVBoxLayout()
                copy.setSpacing(1)
                copy.addWidget(_plain(item['title'], 'section'))
                copy.addWidget(_plain(f"Planned for {item['day']} · {item.get('minutes', 25)} min", 'muted'))
                rl.addLayout(copy, 1)
                move = role(QPushButton('Reschedule'), 'pillAccent')
                move.setFixedHeight(28)
                move.clicked.connect(lambda checked=False, value=item: self._edit_block(value))
                rl.addWidget(move)
                mc_box.addWidget(row)
            left_col.addWidget(miss_card)

        left_col.addStretch(1)

        # Right column: Today's timeline + Daily routines
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        tl_card = role(QFrame(), 'toolGroup')
        tl_box = QVBoxLayout(tl_card)
        tl_box.setContentsMargins(15, 13, 15, 13)
        tl_box.setSpacing(8)
        tl_head = QHBoxLayout()
        tl_head.addWidget(label('Up next · Timeline', 'section'), 1)
        wk_btn = role(QPushButton('Full week →'), 'quiet')
        wk_btn.setFixedHeight(28)
        wk_btn.clicked.connect(lambda: self.navigate.emit(4))
        tl_head.addWidget(wk_btn)
        tl_box.addLayout(tl_head)

        tl_items = 0
        upcoming = []
        for event in self.events:
            interval = _event_interval(event)
            if interval and interval[1] > now and interval[0].date() == now.date() and event.get('status') != 'cancelled':
                mins = max(1, int((interval[1] - interval[0]).total_seconds() // 60))
                upcoming.append((interval[0], event.get('summary', 'Class'), event.get('location') or 'Scheduled class', mins))
        for start, title, loc, mins in sorted(upcoming)[:2]:
            self._add_timeline_row(tl_box, 'timelineAccent', f'{start:%H:%M}', title, f'{loc} · {mins} min', 'accent')
            tl_items += 1

        # Protected next prayer row from cached times
        try:
            from annie.prayer_times import NAMES, PrayerStore, next_prayer
            p_store = PrayerStore(root)
            p_settings = p_store.settings()
            p_cache = p_store.cache(p_settings)
            nxt = next_prayer(p_cache, now.astimezone(dt.timezone.utc)) if p_cache else None
            if nxt:
                when_dt, p_name = nxt
                ru_name = NAMES.get(p_name, p_name)
                city = p_settings.city.split(',', 1)[0].strip()
                self._add_timeline_row(
                    tl_box, 'timelinePrayer', f'{when_dt:%H:%M}',
                    f'{ru_name} · Protected prayer block',
                    f"{p_cache.get('source') or 'AlAdhan'}" + (f' · {city}' if city else ''),
                    'prayer',
                )
                tl_items += 1
        except Exception:
            pass

        pending = []
        for deadline in deadlines:
            if deadline.get('status', 'open') != 'open':
                continue
            try:
                due = dt.datetime.fromisoformat(deadline['due_at']).astimezone(TZ)
            except (ValueError, KeyError):
                continue
            pending.append((due, deadline))
        for due, item in sorted(pending, key=lambda pair: pair[0])[:3]:
            overdue = due < now
            tag_lbl = 'Overdue' if overdue else 'Due'
            time_lbl = due.strftime('%H:%M') if due.date() == now.date() else due.strftime('%d %b')
            course = (item.get('course') or '').strip()
            sub = f"{tag_lbl} · {due:%d %b %H:%M}" + (f' · {course}' if course else '')
            self._add_timeline_row(
                tl_box,
                'timelineDanger' if overdue else 'timelineWarn',
                time_lbl,
                item['title'],
                sub,
                'danger' if overdue else 'warn',
            )
            tl_items += 1

        if tl_items == 0:
            tl_box.addWidget(self._text('No upcoming classes in the loaded calendar. Open Schedule to refresh.', 'muted'))
        right_col.addWidget(tl_card)

        rt_card = role(QFrame(), 'toolGroup')
        rt_box = QVBoxLayout(rt_card)
        rt_box.setContentsMargins(15, 13, 15, 13)
        rt_box.setSpacing(10)
        rt_head = QHBoxLayout()
        rt_head.addWidget(label('Daily routines', 'section'), 1)
        manage = role(QPushButton('Manage →'), 'quiet')
        manage.setFixedHeight(28)
        manage.clicked.connect(lambda: self.navigate.emit(7))
        rt_head.addWidget(manage)
        rt_box.addLayout(rt_head)
        routines = CompactRoutineWidget(store=HabitStore(root / 'habits.sqlite3'))
        rt_box.addWidget(routines)
        right_col.addWidget(rt_card)
        right_col.addStretch(1)

        self._main_split.addLayout(left_col, 7)
        self._main_split.addLayout(right_col, 5)
        self.body.addLayout(self._main_split)

        self.feedback.setText(' '.join(warnings) or 'Suggested times use your loaded calendar and cached prayer times. Accepted actions stay local.')
        if prayer_source:
            self.feedback.setText(self.feedback.text() + f' Prayer times: {prayer_source}.')
        else:
            self.feedback.setText(self.feedback.text() + ' Prayer times are not cached for today; check them before accepting a slot.')

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = event.size().width()
        if getattr(self, '_attention_box', None) is not None:
            d = QBoxLayout.TopToBottom if w < 760 else QBoxLayout.LeftToRight
            if self._attention_box.direction() != d:
                self._attention_box.setDirection(d)
        if getattr(self, '_main_split', None) is not None:
            d = QBoxLayout.TopToBottom if w < 780 else QBoxLayout.LeftToRight
            if self._main_split.direction() != d:
                self._main_split.setDirection(d)

    def _decide(self, item, status):
        try:
            self.store.decide(item, status)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.feedback.setText(str(exc))
            return
        self.reload()

    def _edit_block(self, item=None):
        dialog = QDialog(self)
        dialog.setWindowTitle('Edit study block' if item else 'Add study block')
        form = QFormLayout(dialog)
        title = QLineEdit(item.get('title', '') if item else '')
        title.setMaxLength(160)
        course = QLineEdit(item.get('course', '') if item else '')
        course.setMaxLength(100)
        start = QDateTimeEdit()
        start.setCalendarPopup(True)
        start.setDisplayFormat('dd MMM yyyy HH:mm')
        now = self.clock()
        initial = now + dt.timedelta(minutes=10)
        if item and item.get('start') and item['day'] >= now.date().isoformat():
            initial = dt.datetime.fromisoformat(item['start']).astimezone(TZ)
        start.setDateTime(QDateTime.fromString(initial.strftime('%Y-%m-%dT%H:%M'), 'yyyy-MM-ddTHH:mm'))
        minutes = QSpinBox()
        minutes.setRange(1, 720)
        minutes.setSuffix(' min')
        minutes.setValue(item['minutes'] if item else 25)
        pinned = QCheckBox('Pin in the weekly plan')
        pinned.setChecked(bool(item and item.get('pinned')))
        form.addRow('Title', title)
        form.addRow('Course', course)
        form.addRow('Starts (UTC+05)', start)
        form.addRow('Duration', minutes)
        form.addRow(pinned)
        message = label('')
        message.setWordWrap(True)
        form.addRow(message)
        actions = QHBoxLayout()
        save = role(QPushButton('Save study block'), 'primary')
        cancel = QPushButton('Cancel')
        cancel.clicked.connect(dialog.reject)
        actions.addWidget(cancel)
        actions.addWidget(save)
        form.addRow(actions)

        def commit():
            try:
                self.store.schedule(item, title=title.text(), course=course.text(),
                                    start=start.dateTime().toString('yyyy-MM-ddTHH:mm') + '+05:00',
                                    minutes=minutes.value(), pinned=pinned.isChecked())
            except (ValueError, OSError, sqlite3.Error) as exc:
                message.setText(str(exc))
                return
            dialog.accept()

        save.clicked.connect(commit)
        apply_theme(dialog)
        animate_dialog_in(dialog)
        if dialog.exec_() == QDialog.Accepted:
            self.reload()

    def _complete(self, item):
        if item.get('action_id'):
            from annie.lecture_actions import ActionStore
            ActionStore(self.root).mark_task_done(item['action_id'])
        self._decide(item, 'done')
