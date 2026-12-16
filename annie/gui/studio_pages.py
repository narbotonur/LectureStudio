"""Task-based entry points, Calm Glass Home dashboard, and visual theme selector."""
import datetime as dt
from pathlib import Path
import sqlite3

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFrame,
                             QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                             QVBoxLayout, QWidget)

from annie.gui.design import (STUDIO_THEME_LABELS, STUDIO_THEMES, UI_FONT, apply_theme,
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
    def __init__(self, record, import_audio, library, plan, study, phone_qr=None, review=None, open_lecture=None):
        super().__init__()
        self._review_cb = review or plan
        self._open_lecture_cb = open_lecture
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
        for action in (self.record, self.import_audio, self.library):
            actions.addWidget(action)
        actions.addStretch(1)
        lead.addLayout(actions)
        layout.addWidget(lecture)

        # Attention Strip: Pending review findings + Open deadlines / Today's plan
        attention = QGridLayout()
        attention.setSpacing(12)
        attention.setColumnStretch(0, 1)
        attention.setColumnStretch(1, 1)

        review_card = role(QFrame(), 'attentionCard')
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
        attention.addWidget(review_card, 0, 0)

        plan_card = role(QFrame(), 'attentionCard')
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
        attention.addWidget(plan_card, 0, 1)
        layout.addLayout(attention)

        # Lower 2-column cards: Recent lectures + Study & routines snapshot
        tasks = QGridLayout()
        tasks.setSpacing(12)
        tasks.setColumnStretch(0, 1)
        tasks.setColumnStretch(1, 1)

        recent_card = role(QFrame(), 'toolGroup')
        recent_col = QVBoxLayout(recent_card)
        recent_col.setContentsMargins(16, 14, 16, 14)
        recent_col.setSpacing(8)
        recent_head = QHBoxLayout()
        recent_head.addWidget(label('Recent lectures', 'section'), 1)
        recent_head.addWidget(button('Plan your day', plan, 'quiet'))
        recent_col.addLayout(recent_head)
        self._recent_box = QVBoxLayout()
        self._recent_box.setSpacing(4)
        recent_col.addLayout(self._recent_box)
        recent_col.addStretch(1)
        tasks.addWidget(recent_card, 0, 0)

        study_card = role(QFrame(), 'toolGroup')
        study_col = QVBoxLayout(study_card)
        study_col.setContentsMargins(16, 14, 16, 14)
        study_col.setSpacing(8)
        study_col.addWidget(label('Study, routines & prayer', 'section'))
        study_col.addWidget(_description('Run the focus timer, review flashcards, log daily routines, or test GPA scenarios.'))
        self._study_status_lbl = _text_label('No saved routines yet.', 'muted')
        study_col.addWidget(self._study_status_lbl)
        self._prayer_status_lbl = _text_label('Prayer widget schedule is not cached yet.', 'muted')
        study_col.addWidget(self._prayer_status_lbl)
        study_col.addStretch(1)
        study_col.addWidget(button('Open study tools', study), alignment=Qt.AlignLeft)
        tasks.addWidget(study_card, 0, 1)

        layout.addLayout(tasks)
        layout.addStretch(1)

    def _update_date_eyebrow(self):
        today = dt.datetime.now().strftime('%A, %d %B').upper()
        self._date_eyebrow.setText(f'{today} · LOCAL-FIRST WORKSPACE')

    def refresh_summary(self, data_dir):
        self._update_date_eyebrow()
        root = Path(data_dir)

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

        open_deadlines = 0
        next_due = ''
        try:
            from annie.deadlines import DeadlineStore
            rows = [d for d in DeadlineStore(root).load() if d.get('status', 'open') == 'open']
            open_deadlines = len(rows)
            if rows:
                first = sorted(rows, key=lambda r: r.get('due_at', ''))[0]
                next_due = f"Next: {first.get('title', 'Deadline')} ({first.get('course') or 'Course'})"
        except (OSError, ValueError):
            open_deadlines = 0
        self._deadline_badge.setText(str(open_deadlines))
        self._deadline_sub.setText(next_due or 'Classes, protected prayer blocks & Campus Radar')

        # Recent lectures
        while self._recent_box.count():
            item = self._recent_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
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

        # Routines & next prayer
        try:
            from annie.habits import HabitStore
            habits = HabitStore(root / 'habits.sqlite3').habits()
            self._study_status_lbl.setText(
                f'{len(habits)} active daily routine(s) tracked locally.' if habits
                else 'Add morning/evening routines in Study -> Routines.'
            )
        except (OSError, ValueError, sqlite3.Error):
            self._study_status_lbl.setText('Daily routines tracked locally in Study.')

        try:
            from annie.prayer_times import NAMES, PrayerStore, next_prayer
            store = PrayerStore(root)
            settings = store.settings()
            data = store.cache(settings)
            upcoming = next_prayer(data) if data else None
            if upcoming:
                when, name = upcoming
                city = settings.city.split(',', 1)[0].strip() or ''
                loc = f' · {city}' if city else ''
                self._prayer_status_lbl.setText(f'Protected block: {NAMES.get(name, name)} at {when:%H:%M}{loc}')
            else:
                self._prayer_status_lbl.setText('Configure city in the Namaz widget to protect prayer blocks.')
        except (OSError, ValueError):
            self._prayer_status_lbl.setText('Configure city in the Namaz widget to protect prayer blocks.')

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
    """Visual Calm Glass theme selector card with live mini palette swatch."""
    def __init__(self, theme_key, title, subtitle, parent=None):
        super().__init__(parent)
        self.theme_key = theme_key
        self._title = title
        self._subtitle = subtitle
        self._hovered = False
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(58)
        self.setMinimumWidth(160)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName(title)

    def sizeHint(self):
        return QSize(210, 58)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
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
            bg = QColor(active_pal['raised'] if self._hovered else active_pal['input'])
            bg.setAlpha(210 if active_pal['light'] else 140)
            border = QColor(active_pal['border_hi'] if self._hovered else active_pal['border'])
            pen_w = 1.0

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
