"""Control optional activity measurement and compare it with the study timer."""
import datetime as dt
import sqlite3
import sys

from PyQt5.QtCore import QObject, QTimer, Qt
from PyQt5.QtWidgets import QCheckBox, QComboBox, QDialog, QHBoxLayout, QListWidget, QMessageBox, QVBoxLayout

from annie.activity_tracking import ActivityStore, AppSampler, SAMPLE_SECONDS
from annie.gui.design import apply_theme, button, label
from annie.study_sessions import duration_text


class ActivityController(QObject):
    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root, self.store, self.sampler = root, None, None
        self.error = ''
        self.supported = sys.platform in ('win32', 'darwin')
        self.timer = QTimer(self, interval=SAMPLE_SECONDS * 1000)
        self.timer.timeout.connect(self._sample)

    def resume(self):
        if self.supported and not self.timer.isActive() and (self.root / 'app-activity.sqlite3').exists():
            try:
                if self.get_store().enabled():
                    self.timer.start()
            except (OSError, sqlite3.Error) as exc:
                self.error = f'Activity storage is unavailable. {exc}'

    def get_store(self):
        if self.store is None:
            self.store = ActivityStore(self.root)
            self.sampler = AppSampler(self.store)
        return self.store

    def enable(self, enabled):
        if not self.supported:
            return
        self.get_store().set_enabled(enabled)
        self.pause()
        self.error = ''
        if enabled:
            self.timer.start()
            self._sample()

    def pause(self):
        self.timer.stop()
        if self.sampler:
            self.sampler.previous = None

    def _sample(self):
        try:
            self.sampler.tick()
        except (ImportError, AttributeError, OSError, sqlite3.Error):
            self.pause()
            self.error = 'Application activity could not be measured on this computer.'


class ActivityDialog(QDialog):
    def __init__(self, controller, study, parent=None):
        super().__init__(parent)
        self.controller, self.study = controller, study
        self.store = controller.get_store()
        self.setWindowTitle('Application activity')
        self.resize(580, 460)
        layout = QVBoxLayout(self)
        layout.addWidget(label('Application activity', 'title'))
        detail = label('Counts foreground app time while Studio is open. Saves daily totals and app names on this computer.')
        detail.setWordWrap(True)
        layout.addWidget(detail)
        self.enabled = QCheckBox('Measure application activity')
        self.enabled.setChecked(self.store.enabled() and controller.supported)
        self.enabled.setEnabled(controller.supported)
        self.enabled.toggled.connect(self._enable)
        layout.addWidget(self.enabled)
        row = QHBoxLayout()
        self.period = QComboBox()
        for title, days in (('Today', 1), ('Last 7 days', 7), ('Last 30 days', 30)):
            self.period.addItem(title, days)
        self.period.setCurrentIndex(1)
        self.period.currentIndexChanged.connect(self._refresh)
        row.addWidget(self.period)
        row.addStretch(1)
        row.addWidget(button('Refresh', self._refresh))
        layout.addLayout(row)
        self.summary = label('', 'section')
        layout.addWidget(self.summary)
        self.apps = QListWidget()
        layout.addWidget(self.apps, 1)
        self.status = label('')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        row.addWidget(button('Clear activity history…', self._clear))
        row.addStretch(1)
        row.addWidget(button('Close', self.accept))
        layout.addLayout(row)
        self._refresh()
        apply_theme(self)

    def _enable(self, enabled):
        try:
            self.controller.enable(enabled)
            self._refresh()
        except (OSError, sqlite3.Error) as exc:
            self.enabled.blockSignals(True)
            self.enabled.setChecked(not enabled)
            self.enabled.blockSignals(False)
            self.status.setText(str(exc))

    def _refresh(self):
        last = dt.date.today()
        first = last - dt.timedelta(days=self.period.currentData() - 1)
        rows = self.store.totals(first, last)
        start = dt.datetime.combine(first, dt.time()).timestamp()
        tracked_study = self.study.totals(start=start)
        tracked_apps = sum(seconds for _, seconds in rows)
        self.summary.setText(f'Apps {duration_text(tracked_apps)}  ·  Study timer {duration_text(tracked_study)}')
        self.apps.clear()
        self.apps.addItems([f'{name}  ·  {duration_text(seconds)}' for name, seconds in rows])
        self.status.setText(self.controller.error or ('Available on Windows and macOS.' if not self.controller.supported
                            else 'Your computer must stay active for time to count.' if self.enabled.isChecked()
                            else 'Activity tracking is off.'))

    def _clear(self):
        reply = QMessageBox.question(self, 'Clear activity history?',
                                     'Delete every saved application activity total from this profile?',
                                     QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if reply == QMessageBox.Yes:
            try:
                self.store.clear()
                self.controller.sampler.previous = None
                self._refresh()
            except sqlite3.Error as exc:
                self.status.setText(str(exc))
