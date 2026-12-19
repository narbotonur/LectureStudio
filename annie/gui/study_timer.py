"""Study-session page, with one-second display ticks and background calendar sync."""
import datetime as dt
import sqlite3
import time

import math

from PyQt5.QtCore import QAbstractAnimation, QDate, QDateTime, QEasingCurve, QRectF, QThread, QTime, QTimer, QVariantAnimation, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (QBoxLayout, QButtonGroup, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
                            QPushButton, QComboBox, QInputDialog, QScrollArea, QDialog,
                            QFormLayout, QDateTimeEdit, QSlider, QSpinBox, QCheckBox, QDialogButtonBox,
                            QMessageBox, QSizePolicy,
                            QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)

from annie import config as cfg
from annie.focus_audio import AMBIENT_SOUNDS, VALID_AMBIENT_SOUNDS, AmbientSoundEngine
from annie.gui.animations import animate_dialog_in
from annie.gui.design import MONO_FONT, UI_FONT, apply_theme, current_palette, role, label
from annie.study_sessions import StudyStore, TZ, duration_text


class FocusRingWidget(QWidget):
    """Circular Calm Glass focus timer ring with smooth arc interpolation & breathing pulse."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(188, 188)
        self._clock_text = '25:00'
        self._subtitle = 'Ready · Deep focus'
        self._fraction = 1.0
        self._display_fraction = 1.0
        self._active = False
        self._pulse_phase = 0.0
        self._arc_anim = None
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(45)
        self._pulse_timer.timeout.connect(self._step_pulse)

    def _step_pulse(self):
        self._pulse_phase = (self._pulse_phase + 0.14) % (2.0 * math.pi)
        self.update()

    def set_state(self, clock_text, subtitle, fraction=1.0, active=False):
        self._clock_text = clock_text
        self._subtitle = subtitle
        target = max(0.0, min(1.0, float(fraction)))
        was_active = self._active
        self._active = bool(active)

        if self._active and not self.testAttribute(Qt.WA_DontShowOnScreen) and self.isVisible():
            if not self._pulse_timer.isActive():
                self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._pulse_phase = 0.0

        if abs(target - self._fraction) > 0.002 or was_active != self._active:
            self._fraction = target
            disp_target = target if self._active else 1.0
            if self._arc_anim is not None:
                self._arc_anim.stop()
                self._arc_anim = None
            if not self.testAttribute(Qt.WA_DontShowOnScreen) and self.isVisible() and abs(disp_target - self._display_fraction) > 0.015:
                anim = QVariantAnimation(self)
                anim.setDuration(260)
                anim.setStartValue(self._display_fraction)
                anim.setEndValue(disp_target)
                anim.setEasingCurve(QEasingCurve.OutCubic)
                anim.valueChanged.connect(lambda v: (setattr(self, '_display_fraction', float(v)), self.update()))
                anim.finished.connect(lambda: setattr(self, '_arc_anim', None))
                self._arc_anim = anim
                anim.start(QAbstractAnimation.DeleteWhenStopped)
            else:
                self._display_fraction = disp_target
        self.update()

    def hideEvent(self, event):
        self._pulse_timer.stop()
        super().hideEvent(event)

    def paintEvent(self, _event):
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(14, 14, self.width() - 28, self.height() - 28)

        track = QColor(pal['border'])
        track.setAlpha(155)
        p.setPen(QPen(track, 8.0, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(rect, 0, 360 * 16)

        accent = QColor(pal['accent'])
        glow = QColor(accent)
        pulse_alpha = 52 + int(28 * (0.5 + 0.5 * math.sin(self._pulse_phase))) if self._active else 46
        glow.setAlpha(pulse_alpha)
        span = int(round(-360 * 16 * self._display_fraction))
        if span != 0:
            p.setPen(QPen(glow, 14.5, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, span)
            p.setPen(QPen(accent, 8.0, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, span)

        p.setPen(QColor(pal['text']))
        p.setFont(QFont(MONO_FONT, 22, QFont.Bold))
        p.drawText(QRectF(16, 56, self.width() - 32, 42), Qt.AlignCenter, self._clock_text)

        p.setPen(QColor(pal['muted']))
        p.setFont(QFont(UI_FONT, 9))
        p.drawText(QRectF(18, 98, self.width() - 36, 26), Qt.AlignCenter, self._subtitle)


class StudySyncThread(QThread):
    synced = pyqtSignal(str)

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store

    def run(self):
        try:
            from annie.calendar_service import get_service
            from googleapiclient.errors import HttpError
            service = get_service(interactive=False)
            if service is None:
                raise RuntimeError('Connect Google Calendar to sync your sessions.')
            for session in self.store.pending_sync():
                if self.isInterruptionRequested():
                    return
                body = self.store.event_body(session)
                try:
                    service.events().insert(calendarId='primary', body=body).execute()
                except HttpError as exc:
                    if exc.resp.status != 409:
                        raise
                    # A previous request may have succeeded before losing its reply.
                    existing = service.events().get(calendarId='primary', eventId=body['id']).execute()
                    if existing.get('extendedProperties', {}).get('private', {}).get('annieStudySession') != session['id']:
                        raise RuntimeError('Calendar event ID conflict; session remains saved locally.')
                    changed = _calendar_changes(existing, body)
                    if changed:
                        service.events().patch(calendarId='primary', eventId=body['id'], body=changed).execute()
                self.store.mark_sync(session['id'], revision=session['sync_revision'])
            self.synced.emit('Synced to Google Calendar.')
        except Exception as exc:
            message = str(exc)
            for session in self.store.pending_sync():
                self.store.mark_sync(session['id'], message, revision=session['sync_revision'])
            self.synced.emit('Saved locally · Google Calendar sync pending. You can retry below.')


def _calendar_changes(existing, body):
    changed = {key: body[key] for key in ('summary', 'description') if existing.get(key) != body[key]}
    for key in ('start', 'end'):
        raw = existing.get(key, {}).get('dateTime')
        try:
            same_time = dt.datetime.fromisoformat(raw) == dt.datetime.fromisoformat(body[key]['dateTime'])
        except (ValueError, TypeError):
            same_time = False
        if not same_time:
            changed[key] = body[key]
    return changed


class CompletedSessionDialog(QDialog):
    def __init__(self, subjects, session=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Edit study session' if session else 'Add completed session')
        self.session = session
        form = QFormLayout(self)
        self.subject = QComboBox()
        for row in subjects:
            self.subject.addItem(row['name'], row['id'])
        if session:
            self.subject.setCurrentIndex(self.subject.findData(session['subject_id']))
        form.addRow('Subject', self.subject)
        self.started = None
        self.sync = None
        if not session:
            start = dt.datetime.now(TZ) - dt.timedelta(minutes=25)
            self.started = QDateTimeEdit(QDateTime(QDate(start.year, start.month, start.day),
                                                   QTime(start.hour, start.minute, start.second)))
            self.started.setCalendarPopup(True)
            self.started.setDisplayFormat('yyyy-MM-dd HH:mm:ss')
            form.addRow('Start (UTC+05)', self.started)
            self.sync = QCheckBox('Sync this session to Google Calendar')
            form.addRow(self.sync)
        initial = max(0, int(session['seconds'])) if session else 25 * 60
        self.original_duration = divmod(initial, 60)
        self.minutes = QSpinBox()
        self.minutes.setMaximum(max(525600, self.original_duration[0]))
        self.minutes.setValue(self.original_duration[0])
        self.minutes.setSuffix(' min')
        self.seconds = QSpinBox()
        self.seconds.setRange(0, 59)
        self.seconds.setValue(self.original_duration[1])
        self.seconds.setSuffix(' s')
        fields = QHBoxLayout()
        fields.addWidget(self.minutes)
        fields.addWidget(self.seconds)
        form.addRow('Active time', fields)
        if session:
            hint = label('A duration correction records one continuous block from the original start.')
            hint.setWordWrap(True)
            form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setEnabled(bool(subjects))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        apply_theme(self)

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)

    def values(self):
        duration = (self.minutes.value(), self.seconds.value())
        seconds = duration[0] * 60 + duration[1]
        if self.session:
            return self.subject.currentData(), None, None if duration == self.original_duration else seconds, False
        when = dt.datetime.combine(self.started.date().toPyDate(), self.started.time().toPyTime(), TZ)
        return self.subject.currentData(), when.timestamp(), seconds, self.sync.isChecked()


class StudyTimerPage(QWidget):
    sessions_changed = pyqtSignal()
    timer_changed = pyqtSignal(str)
    focus_state_changed = pyqtSignal(dict)
    open_gpa_requested = pyqtSignal()

    def __init__(self, parent=None, store=None, gpa_store=None, audio_engine=None):
        super().__init__(parent)
        self.store = store or StudyStore()
        self.gpa_store = gpa_store
        self.gpa_summary = None
        self._owns_audio_engine = audio_engine is None
        self._audio_engine = audio_engine or AmbientSoundEngine()
        init_vol = max(0, min(100, int(getattr(cfg, 'FOCUS_AMBIENT_VOLUME', 35))))
        self._audio_engine.set_volume(init_vol)
        saved_amb = str(getattr(cfg, 'FOCUS_AMBIENT_SOUND', 'off') or 'off')
        if saved_amb in VALID_AMBIENT_SOUNDS and saved_amb != 'off':
            self._audio_engine.last_active_mode = saved_amb
        self._prayer_nudge_override = None
        self._prayer_cache_at = 0.0
        self._prayer_cache_val = ('', '')
        self._active = self.store.active()
        self._sync_worker = None
        self._stopping = False
        self._totals_base = (0, 0, 0)
        self._totals_time = 0
        self._totals_day = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        content = QWidget()
        content.setObjectName('homeContent')
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(12)
        layout.addWidget(label('Study time', 'title'))
        subtitle = label('Choose your subject, settle in, and track the time you actually study.')
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        stats = QHBoxLayout()
        self.total_labels = []
        for title in ('Today', 'This week', 'Total study hours'):
            card = role(QFrame(), 'panel')
            box = QVBoxLayout(card)
            box.setContentsMargins(14, 10, 14, 10)
            box.addWidget(label(title, 'muted'))
            value = label('0h 00m', 'section')
            self.total_labels.append(value)
            box.addWidget(value)
            stats.addWidget(card, 1)
        layout.addLayout(stats)

        self.timer_card = role(QFrame(), 'panel')
        timer_layout = QVBoxLayout(self.timer_card)
        timer_layout.setContentsMargins(20, 16, 20, 18)
        timer_layout.setSpacing(12)
        preset_row = QHBoxLayout()
        preset_row.addWidget(label('Focus Timer', 'section'), 1)
        self._preset_minutes = 25
        self._preset_group = QButtonGroup(self)
        self._preset_group.setExclusive(True)
        self.preset_buttons = {}
        for mins in (15, 25, 45, 60):
            chip = role(QPushButton(f'{mins}m'), 'chip')
            chip.setCheckable(True)
            chip.setChecked(mins == self._preset_minutes)
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _=False, m=mins: self._set_preset(m))
            self._preset_group.addButton(chip)
            self.preset_buttons[mins] = chip
            preset_row.addWidget(chip)
        timer_layout.addLayout(preset_row)

        selection = QHBoxLayout()
        selection.setSpacing(8)
        self.subject_picker = QComboBox()
        self.subject_picker.setMinimumWidth(140)
        self.subject_picker.setMinimumContentsLength(10)
        self.subject_picker.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.subject_picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.subject_picker.setAccessibleName('Study subject')
        self.subject_picker.currentIndexChanged.connect(self._selection_changed)
        selection.addWidget(self.subject_picker, 1)
        self.add_button = role(QPushButton('+ New subject'), 'chip')
        self.add_button.setFixedHeight(34)
        self.add_button.clicked.connect(self._add_subject)
        selection.addWidget(self.add_button)
        timer_layout.addLayout(selection)

        self.focus_ring = FocusRingWidget()
        timer_layout.addWidget(self.focus_ring, 0, Qt.AlignCenter)

        self.elapsed_label = label('00:00:00', 'studyClock')
        self.elapsed_label.setAlignment(Qt.AlignCenter)
        self.elapsed_label.setAccessibleName('Active study time')
        self.elapsed_label.hide()
        timer_layout.addWidget(self.elapsed_label)
        self.session_status = label('Ready for your next session.', 'muted')
        self.session_status.setAlignment(Qt.AlignCenter)
        self.session_status.setWordWrap(True)
        timer_layout.addWidget(self.session_status)

        self.prayer_nudge_badge = role(QLabel(''), 'chip')
        self.prayer_nudge_badge.setAlignment(Qt.AlignCenter)
        self.prayer_nudge_badge.setWordWrap(True)
        self.prayer_nudge_badge.setVisible(False)
        timer_layout.addWidget(self.prayer_nudge_badge)

        controls = QHBoxLayout()
        self.start_button = role(QPushButton('Start studying'), 'primary')
        self.start_button.setMinimumHeight(40)
        self.start_button.clicked.connect(self._start)
        self.pause_button = QPushButton('Pause')
        self.pause_button.setMinimumHeight(40)
        self.pause_button.clicked.connect(self._pause_resume)
        self.end_button = role(QPushButton('End session'), 'warmAction')
        self.end_button.setMinimumHeight(40)
        self.end_button.clicked.connect(self._end)
        for button in (self.start_button, self.pause_button, self.end_button):
            controls.addWidget(button, 1)
        timer_layout.addLayout(controls)

        self.ambient_bar = role(QFrame(), 'card')
        amb_row = QHBoxLayout(self.ambient_bar)
        amb_row.setContentsMargins(10, 6, 10, 6)
        amb_row.setSpacing(5)
        amb_row.addWidget(label('Audio', 'muted'))
        self._ambient_group = QButtonGroup(self)
        self._ambient_group.setExclusive(True)
        self.ambient_buttons = {}
        for key, text in AMBIENT_SOUNDS:
            chip = role(QPushButton(text), 'chip')
            chip.setCheckable(True)
            chip.setChecked(key == 'off')
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _=False, k=key: self.set_ambient_sound(k))
            self._ambient_group.addButton(chip)
            self.ambient_buttons[key] = chip
            amb_row.addWidget(chip)
        self.ambient_volume_slider = QSlider(Qt.Horizontal)
        self.ambient_volume_slider.setRange(0, 100)
        self.ambient_volume_slider.setValue(init_vol)
        self.ambient_volume_slider.setFixedWidth(64)
        self.ambient_volume_slider.setAccessibleName('Ambient audio volume')
        self.ambient_volume_slider.setToolTip('Ambient focus audio volume')
        self.ambient_volume_slider.valueChanged.connect(lambda v: self.set_ambient_volume(v, persist=True))
        self.ambient_volume_label = label(f'{init_vol}%', 'muted')
        self.ambient_volume_label.setMinimumWidth(30)
        amb_row.addStretch()
        amb_row.addWidget(self.ambient_volume_slider)
        amb_row.addWidget(self.ambient_volume_label)
        timer_layout.addWidget(self.ambient_bar)

        detail = label('Pause for breaks. Running timers continue while Studio is closed.\n'
                       'Completed sessions appear in Schedule. Pending sessions sync when Google Calendar is connected.')
        detail.setAlignment(Qt.AlignCenter)
        detail.setWordWrap(True)
        timer_layout.addWidget(detail)

        self.history_panel = role(QFrame(), 'panel')
        hp_col = QVBoxLayout(self.history_panel)
        hp_col.setContentsMargins(16, 14, 16, 14)
        hp_col.setSpacing(10)

        history_header = QHBoxLayout()
        history_header.addWidget(label('Recent sessions', 'section'), 1)
        self.add_history_button = QPushButton('Add completed session')
        self.add_history_button.clicked.connect(lambda: self._edit_history())
        history_header.addWidget(self.add_history_button)
        self.edit_history_button = QPushButton('Edit session')
        self.edit_history_button.setEnabled(False)
        self.edit_history_button.clicked.connect(self._edit_selected_history)
        history_header.addWidget(self.edit_history_button)
        hp_col.addLayout(history_header)
        self.history_table = QTableWidget(0, 5)
        self.history_table.setShowGrid(False)
        self.history_table.setHorizontalHeaderLabels(['Subject', 'Started', 'Ended', 'Study time', 'Sync'])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.history_table.verticalHeader().hide()
        self.history_table.verticalHeader().setDefaultSectionSize(36)
        self.history_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.history_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.history_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.history_table.itemSelectionChanged.connect(
            lambda: self.edit_history_button.setEnabled(self._selected_history() is not None))
        self.history_table.doubleClicked.connect(lambda: self._edit_selected_history())
        self.history_table.setMinimumHeight(180)
        self.history_table.setAccessibleName('Completed study sessions')
        hp_col.addWidget(self.history_table, 1)
        self.empty_history = label('Your first completed session will appear here. Choose a subject above to begin.')
        self.empty_history.setWordWrap(True)
        hp_col.addWidget(self.empty_history)

        feedback = QHBoxLayout()
        self.feedback = label('Your progress is saved on this laptop.')
        self.feedback.setWordWrap(True)
        feedback.addWidget(self.feedback, 1)
        self.retry_button = QPushButton('Retry sync')
        self.retry_button.clicked.connect(self.sync_pending)
        feedback.addWidget(self.retry_button)
        hp_col.addLayout(feedback)

        self._study_split = QBoxLayout(QBoxLayout.LeftToRight)
        self._study_split.setSpacing(14)
        self._study_split.addWidget(self.timer_card, 5)
        if self.gpa_store is not None:
            from annie.gui.gpa_tracker import GpaSummaryCard
            self.gpa_summary = GpaSummaryCard(self.gpa_store, self)
            self.gpa_summary.manage_requested.connect(self.open_gpa_requested.emit)
            self._study_split.addWidget(self.gpa_summary, 7)
            layout.addLayout(self._study_split)
            layout.addWidget(self.history_panel, 1)
        else:
            self._study_split.addWidget(self.history_panel, 7)
            layout.addLayout(self._study_split, 1)
        layout.addStretch()

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._retry_timer = QTimer(self)
        self._retry_timer.setInterval(60000)
        self._retry_timer.timeout.connect(self.sync_pending)
        self._retry_timer.start()
        self._load_subjects()
        self._refresh()
        QTimer.singleShot(1000, self.sync_pending)

    def refresh_gpa(self):
        if self.gpa_summary is not None:
            self.gpa_summary.reload()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_study_split'):
            direction = QBoxLayout.TopToBottom if event.size().width() < 860 else QBoxLayout.LeftToRight
            if self._study_split.direction() != direction:
                self._study_split.setDirection(direction)

    def _load_subjects(self, selected=None):
        selected = selected or (self._active['subject_id'] if self._active else self.subject_picker.currentData())
        self.subject_picker.blockSignals(True)
        self.subject_picker.clear()
        self.subject_picker.addItem('Choose subject…', None)
        for subject in self.store.subjects():
            self.subject_picker.addItem(subject['name'], subject['id'])
        self.subject_picker.setCurrentIndex(max(0, self.subject_picker.findData(selected)))
        self.subject_picker.blockSignals(False)
        self._selection_changed()

    def _selection_changed(self):
        if hasattr(self, 'start_button'):
            self.start_button.setEnabled(bool(self.subject_picker.currentData()) and not self._active)

    def _add_subject(self):
        name, accepted = QInputDialog.getText(self, 'New study subject', 'What are you studying?')
        if accepted:
            try:
                subject = self.store.add_subject(name)
                self._load_subjects(subject['id'])
            except Exception as exc:
                self.feedback.setText(str(exc))

    def _start(self):
        try:
            self._active = self.store.start(self.subject_picker.currentData(), sync=True)
            self.feedback.setText('Session started. Pause whenever you take a break.')
            self._refresh()
        except Exception as exc:
            self.feedback.setText(str(exc))

    def _pause_resume(self):
        if self._active:
            self._transition('pause' if self._active['state'] == 'running' else 'resume')

    def _transition(self, action):
        try:
            self.store.transition(self._active['id'], action)
            self._refresh()
        except Exception as exc:
            self.feedback.setText(str(exc))

    def _end(self):
        if not self._active:
            return
        try:
            session = self.store.transition(self._active['id'], 'end')
            seconds = self.store.elapsed(session['id'])
            self.feedback.setText(f"Saved · {session['subject']} · {duration_text(seconds)}")
            self._refresh()
            self.sessions_changed.emit()
            self.sync_pending()
        except Exception as exc:
            self.feedback.setText(str(exc))

    def _refresh(self):
        self._active = self.store.active()
        active = self._active is not None
        self.subject_picker.setEnabled(not active)
        self.add_button.setEnabled(not active)
        self.start_button.setVisible(not active)
        self.pause_button.setVisible(active)
        self.end_button.setVisible(active)
        self._selection_changed()
        if active:
            self.pause_button.setText('Resume' if self._active['state'] == 'paused' else 'Pause')
            started = dt.datetime.fromtimestamp(self._active['started'], TZ)
            self.session_status.setText(f"{'Paused · breaks are excluded' if self._active['state'] == 'paused' else 'Studying'} · Started {started:%d %b, %H:%M}")
            self._elapsed_base = self.store.elapsed(self._active['id'])
        else:
            self._elapsed_base = 0
            self.session_status.setText('Ready for your next session.')
        self._elapsed_time = time.time()
        self._refresh_totals()
        self._refresh_history()
        self._tick()

    def _refresh_totals(self):
        now = time.time()
        date = dt.datetime.fromtimestamp(now, TZ).date()
        day_start = dt.datetime.combine(date, dt.time(), TZ).timestamp()
        week_start = dt.datetime.combine(date - dt.timedelta(days=date.weekday()), dt.time(), TZ).timestamp()
        self._totals_base = tuple(self.store.totals(start, now) for start in (day_start, week_start, 0))
        self._totals_time = now
        self._totals_day = date

    def _set_preset(self, minutes):
        self._preset_minutes = minutes
        self._tick()

    def set_prayer_nudge_override(self, banner: str = None, short_tag: str = None):
        """Test hook / override for deterministic prayer-aware break nudges."""
        if banner is None and short_tag is None:
            self._prayer_nudge_override = None
        else:
            self._prayer_nudge_override = (str(banner or ''), str(short_tag or ''))
        self._tick()

    def _upcoming_prayer_nudge(self, now=None):
        if self._prayer_nudge_override is not None:
            return self._prayer_nudge_override
        if not getattr(cfg, 'PRAYER_REMINDERS_ENABLED', True):
            return ('', '')
        mono = time.monotonic()
        if now is None and (mono - self._prayer_cache_at) < 45.0:
            return self._prayer_cache_val
        result = ('', '')
        try:
            from annie.prayer_times import PrayerStore, next_prayer
            pstore = PrayerStore(cfg.DATA_DIR)
            settings = pstore.settings()
            data = pstore.cache(settings)
            now_utc = now or dt.datetime.now(dt.timezone.utc)
            upcoming = next_prayer(data, now=now_utc) if data else None
            if upcoming is not None:
                when, name = upcoming
                mins = int(math.ceil((when - now_utc).total_seconds() / 60.0))
                limit = max(5, min(30, int(getattr(cfg, 'PRAYER_REMINDER_MINUTES', 10) or 10) + 5))
                if 1 <= mins <= limit:
                    result = (f'☾ {name} in {mins} min — wrap up & make wudu', f'{name} {mins}m')
        except Exception:
            result = ('', '')
        self._prayer_cache_at = mono
        self._prayer_cache_val = result
        return result

    def set_ambient_sound(self, mode: str, persist: bool = True) -> bool:
        target = mode if mode in VALID_AMBIENT_SOUNDS else 'off'
        win = self.window()
        if self._owns_audio_engine and (self.testAttribute(Qt.WA_DontShowOnScreen)
                                        or (win is not None and win.testAttribute(Qt.WA_DontShowOnScreen))):
            self._audio_engine.dry_run = True
        ok = self._audio_engine.set_mode(target)
        actual = self._audio_engine.mode
        btn = self.ambient_buttons.get(actual)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)
        if not ok and target != 'off':
            self.feedback.setText(self._audio_engine.last_error or 'Local audio output unavailable.')
        if persist and (ok or target == 'off'):
            cfg.FOCUS_AMBIENT_SOUND = actual
            try:
                cfg.save_settings()
            except Exception:
                pass
        self._emit_focus_state()
        return ok

    def set_ambient_volume(self, value: int, persist: bool = True):
        clamped = self._audio_engine.set_volume(value)
        if self.ambient_volume_slider.value() != clamped:
            self.ambient_volume_slider.blockSignals(True)
            self.ambient_volume_slider.setValue(clamped)
            self.ambient_volume_slider.blockSignals(False)
        self.ambient_volume_label.setText(f'{clamped}%')
        if persist:
            cfg.FOCUS_AMBIENT_VOLUME = clamped
            try:
                cfg.save_settings()
            except Exception:
                pass

    def toggle_ambient(self):
        next_mode = 'off' if self._audio_engine.is_playing else self._audio_engine.last_active_mode
        return self.set_ambient_sound(next_mode, persist=True)

    def toggle_pause_resume(self):
        self._pause_resume()

    def stop_audio(self):
        self._audio_engine.stop()
        if hasattr(self, 'ambient_buttons') and 'off' in self.ambient_buttons:
            self.ambient_buttons['off'].setChecked(True)
        self._emit_focus_state()

    def current_focus_state(self) -> dict:
        now = time.time()
        active = self._active is not None
        running = active and self._active['state'] == 'running'
        seconds = self._elapsed_base + (max(0.0, now - self._elapsed_time) if running else 0.0) if active else 0.0
        target_sec = max(60, self._preset_minutes * 60)
        if active:
            clock = duration_text(seconds, clock=True) if seconds >= 3600 else f'{int(seconds) // 60:02d}:{int(seconds) % 60:02d}'
            frac = min(1.0, (seconds % target_sec) / target_sec) if seconds >= target_sec else (seconds / target_sec)
            if frac <= 0.0 and seconds > 0:
                frac = 1.0
            subject = str(self._active.get('subject') or 'Study session')
        else:
            clock = f'{self._preset_minutes:02d}:00'
            frac = 0.0
            subject = self.subject_picker.currentText() if self.subject_picker.currentData() else 'Deep focus'
        _, short_nudge = self._upcoming_prayer_nudge()
        amb = self._audio_engine.state()
        return {
            'active': active,
            'running': running,
            'paused': bool(active and not running),
            'subject': subject,
            'clock': clock,
            'fraction': frac,
            'elapsed_sec': int(seconds),
            'target_sec': target_sec,
            'prayer_nudge': short_nudge,
            'ambient_mode': amb['mode'],
            'ambient_playing': amb['playing'],
        }

    def _emit_focus_state(self):
        self.focus_state_changed.emit(self.current_focus_state())

    def _tick(self):
        now = time.time()
        if dt.datetime.fromtimestamp(now, TZ).date() != self._totals_day:
            self._refresh_totals()
        running = self._active is not None and self._active['state'] == 'running'
        seconds = self._elapsed_base + (max(0, now - self._elapsed_time) if running else 0)
        self.elapsed_label.setText(duration_text(seconds, clock=True))
        target_sec = max(60, self._preset_minutes * 60)
        banner_nudge, _ = self._upcoming_prayer_nudge()
        if banner_nudge:
            self.prayer_nudge_badge.setText(banner_nudge)
            if not self.prayer_nudge_badge.isVisible():
                self.prayer_nudge_badge.setVisible(True)
        elif self.prayer_nudge_badge.isVisible():
            self.prayer_nudge_badge.setVisible(False)
        if self._active is not None:
            ring_clock = duration_text(seconds, clock=True) if seconds >= 3600 else f'{int(seconds) // 60:02d}:{int(seconds) % 60:02d}'
            subj = self._active.get('subject') or 'Study session'
            ring_sub = f"{subj} · {'Paused' if not running else 'Deep focus'}"
            frac = min(1.0, (seconds % target_sec) / target_sec) if seconds >= target_sec else (seconds / target_sec)
            if frac <= 0.0 and seconds > 0:
                frac = 1.0
            self.focus_ring.set_state(ring_clock, ring_sub, frac, active=True)
        else:
            picked = self.subject_picker.currentText() if self.subject_picker.currentData() else 'Deep focus'
            self.focus_ring.set_state(f'{self._preset_minutes:02d}:00', f'{picked[:18]}', 1.0, active=False)
        delta = max(0, now - self._totals_time) if running else 0
        for widget, total in zip(self.total_labels, self._totals_base):
            widget.setText(duration_text(total + delta))
        text = ('Paused · ' if self._active and not running else 'Study · ') + duration_text(seconds, clock=True)
        self.timer_changed.emit(text if self._active else '')
        self._emit_focus_state()

    def _refresh_history(self):
        selected = self._selected_history()
        sessions = self.store.history(50)
        self.history_table.setVisible(bool(sessions))
        self.empty_history.setVisible(not sessions)
        self.history_table.setRowCount(len(sessions))
        for row, session in enumerate(sessions):
            values = (session['subject'], dt.datetime.fromtimestamp(session['started'], TZ).strftime('%d %b %H:%M'),
                      dt.datetime.fromtimestamp(session['ended'], TZ).strftime('%d %b %H:%M'),
                      duration_text(session['seconds']), session['sync_state'].capitalize())
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip('Google Calendar: ' + session['sync_state'])
                if column == 0:
                    item.setData(Qt.UserRole, session)
                self.history_table.setItem(row, column, item)
            if selected and selected['id'] == session['id']:
                self.history_table.selectRow(row)
        self.retry_button.setVisible(bool(self.store.pending_sync()))

    def _selected_history(self):
        row = self.history_table.currentRow()
        item = self.history_table.item(row, 0)
        return item.data(Qt.UserRole) if item and item.isSelected() else None

    def _edit_selected_history(self):
        session = self._selected_history()
        if session:
            self._edit_history(session)

    def _edit_history(self, session=None):
        subjects = self.store.subjects()
        if not subjects:
            QMessageBox.information(self, 'Add a study subject', 'Create a subject before logging a completed session.')
            return
        dialog = CompletedSessionDialog(subjects, session, self)
        while dialog.exec_() == QDialog.Accepted:
            subject, started, seconds, sync = dialog.values()
            try:
                updated = (self.store.update_completed(session['id'], subject, seconds)
                           if session else self.store.record_completed(subject, started, seconds, sync=sync))
            except (ValueError, OSError, sqlite3.Error) as exc:
                QMessageBox.warning(dialog, 'Could not save session', str(exc))
                continue
            self.feedback.setText(f"Saved completed session · {updated['subject']}")
            self._refresh()
            self.sessions_changed.emit()
            self.sync_pending()
            return

    def sync_pending(self):
        if self._stopping or self._sync_worker is not None or not self.store.pending_sync():
            return
        self.retry_button.setEnabled(False)
        self._sync_worker = StudySyncThread(self.store, self)
        self._sync_worker.synced.connect(self._sync_result)
        self._sync_worker.finished.connect(self._sync_finished)
        self._sync_worker.start()

    def _sync_result(self, message):
        self.feedback.setText(message)
        self._refresh_history()
        self.sessions_changed.emit()

    def _sync_finished(self):
        worker = self._sync_worker
        self._sync_worker = None
        self.retry_button.setEnabled(True)
        if worker:
            worker.deleteLater()

    def has_running_job(self):
        return self._sync_worker is not None

    def stop_background(self):
        self._stopping = True
        self._timer.stop()
        self._retry_timer.stop()
        self.stop_audio()
        if self._sync_worker:
            self._sync_worker.requestInterruption()

    def closeEvent(self, event):
        self.stop_audio()
        super().closeEvent(event)

    def resume_background(self):
        self._stopping = False
        self._timer.start()
        self._retry_timer.start()
        self._refresh()
        self.sync_pending()
