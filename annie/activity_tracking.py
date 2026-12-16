"""Opt-in daily totals for foreground application activity."""
from contextlib import closing
import datetime as dt
from pathlib import Path
import sqlite3
import sys
import time


SAMPLE_SECONDS = 10
IDLE_SECONDS = 90


def foreground_app():
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        import psutil

        class LastInput(ctypes.Structure):
            _fields_ = [('size', wintypes.UINT), ('tick', wintypes.DWORD)]

        user = ctypes.windll.user32
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        last = LastInput(ctypes.sizeof(LastInput), 0)
        if not user.GetLastInputInfo(ctypes.byref(last)):
            return ''
        if (ctypes.windll.kernel32.GetTickCount() - last.tick) & 0xffffffff > IDLE_SECONDS * 1000:
            return ''
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(pid))
        try:
            return psutil.Process(pid.value).name() if pid.value else ''
        except psutil.Error:
            return ''
    if sys.platform == 'darwin':
        from AppKit import NSWorkspace
        from Quartz import CGEventSourceSecondsSinceLastEventType, kCGAnyInputEventType, kCGEventSourceStateCombinedSessionState
        if CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateCombinedSessionState, kCGAnyInputEventType) > IDLE_SECONDS:
            return ''
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return str(app.localizedName() or '') if app else ''
    return ''


class ActivityStore:
    def __init__(self, root):
        self.path = Path(root) / 'app-activity.sqlite3'
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value INT NOT NULL);
                CREATE TABLE IF NOT EXISTS totals (
                    day TEXT NOT NULL, app TEXT NOT NULL, seconds INTEGER NOT NULL,
                    PRIMARY KEY(day, app));
            """)

    def enabled(self):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT value FROM settings WHERE name='enabled'").fetchone()
        return bool(row and row[0])

    def set_enabled(self, enabled):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO settings VALUES ('enabled',?)", (int(enabled),))

    def add(self, day, app, seconds):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('''INSERT INTO totals VALUES (?,?,?) ON CONFLICT(day,app)
                          DO UPDATE SET seconds=seconds+excluded.seconds''', (day.isoformat(), app, seconds))

    def totals(self, first, last):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute('''SELECT app,SUM(seconds) FROM totals WHERE day BETWEEN ? AND ?
                                 GROUP BY app ORDER BY SUM(seconds) DESC, app''',
                              (first.isoformat(), last.isoformat())).fetchall()

    def clear(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('DELETE FROM totals')


class AppSampler:
    def __init__(self, store, sample=foreground_app):
        self.store = store
        self.sample = sample
        self.previous = None

    def tick(self, *, point=None, today=None):
        point = time.monotonic() if point is None else point
        today = dt.date.today() if today is None else today
        app = self.sample().strip()[:160]
        previous = self.previous
        self.previous = point, today, app
        if previous and previous[1] == today and app and app == previous[2]:
            seconds = round(point - previous[0])
            if 0 < seconds <= SAMPLE_SECONDS * 2:
                self.store.add(today, app, seconds)
