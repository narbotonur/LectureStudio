"""Unit and UI tests for 10-minute prayer/wudu reminders and Bismillah splash."""
import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from annie import config as cfg
from annie.gui.startup_splash import BismillahSplash
from annie.meeting_prompt import MeetingPromptController
from annie.prayer_reminders import (
    PrayerReminderPopup,
    PrayerReminderStateStore,
    find_due_prayer_reminder,
)


class PrayerReminderLogicTests(unittest.TestCase):
    @staticmethod
    def _sample_cache(now):
        tz = now.tzinfo or dt.timezone(dt.timedelta(hours=5))
        day_iso = now.date().isoformat()
        times = {
            'Fajr': (now - dt.timedelta(hours=5)).astimezone(tz).isoformat(),
            'Sunrise': (now + dt.timedelta(minutes=5)).astimezone(tz).isoformat(),
            'Dhuhr': (now + dt.timedelta(hours=2)).astimezone(tz).isoformat(),
            'Asr': (now + dt.timedelta(minutes=9)).astimezone(tz).isoformat(),
            'Maghrib': (now + dt.timedelta(hours=4)).astimezone(tz).isoformat(),
            'Isha': (now + dt.timedelta(hours=6)).astimezone(tz).isoformat(),
        }
        return {'timezone': 'Asia/Almaty', 'days': [{'date': day_iso, 'times': times}]}

    def test_triggers_ten_minutes_before_asr_with_wudu_copy_and_skips_sunrise(self):
        tz = dt.timezone(dt.timedelta(hours=5))
        now = dt.datetime(2026, 12, 16, 14, 32, tzinfo=tz)
        cache = self._sample_cache(now)
        reminder = find_due_prayer_reminder(cache, now=now, lead_minutes=10)
        self.assertIsNotNone(reminder)
        self.assertEqual(reminder.prayer_name, 'Asr')
        self.assertEqual(reminder.minutes_left, 9)
        self.assertIn('До Асра осталось 9 мин', reminder.title)
        self.assertIn('омовение', reminder.subtitle)

    def test_never_triggers_twice_for_same_prayer_day_and_resets_next_day(self):
        tz = dt.timezone(dt.timedelta(hours=5))
        now = dt.datetime(2026, 12, 16, 14, 32, tzinfo=tz)
        cache = self._sample_cache(now)
        with tempfile.TemporaryDirectory() as tmp:
            state = PrayerReminderStateStore(Path(tmp) / 'state.json')
            first = find_due_prayer_reminder(cache, now=now, lead_minutes=10, notified_keys=state.notified_today(now))
            self.assertIsNotNone(first)
            state.mark_notified(first.key, now)
            second = find_due_prayer_reminder(cache, now=now, lead_minutes=10, notified_keys=state.notified_today(now))
            self.assertIsNone(second)
            next_day = now + dt.timedelta(days=1)
            self.assertEqual(state.notified_today(next_day), set())

    def test_controller_checks_prayer_cache_and_respects_toggle(self):
        QApplication.instance() or QApplication([])
        controller = MeetingPromptController(None, lambda *_: None)
        controller.prayer_prompt = MagicMock()
        controller.prayer_prompt.isVisible.return_value = False
        tz = dt.timezone(dt.timedelta(hours=5))
        now = dt.datetime(2026, 12, 16, 14, 32, tzinfo=tz)

        from annie.prayer_times import PrayerSettings, PrayerStore
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ps = PrayerStore(root)
            pset = PrayerSettings(city='Almaty', country='Kazakhstan')
            ps.save_settings(pset)
            cache = self._sample_cache(now)
            cache['signature'] = pset.signature
            ps.save_cache(cache)

            controller._prayer_store_root = root
            controller._prayer_state = PrayerReminderStateStore(root / 'state.json')

            orig_enabled = cfg.PRAYER_REMINDERS_ENABLED
            orig_mins = cfg.PRAYER_REMINDER_MINUTES
            try:
                cfg.PRAYER_REMINDERS_ENABLED = False
                controller._check_prayer_reminders(now=now)
                controller.prayer_prompt.present.assert_not_called()

                cfg.PRAYER_REMINDERS_ENABLED = True
                cfg.PRAYER_REMINDER_MINUTES = 10
                controller._check_prayer_reminders(now=now)
                controller.prayer_prompt.present.assert_called_once()

                # Calling a second time on the same day must not re-fire.
                controller._check_prayer_reminders(now=now)
                controller.prayer_prompt.present.assert_called_once()
            finally:
                cfg.PRAYER_REMINDERS_ENABLED = orig_enabled
                cfg.PRAYER_REMINDER_MINUTES = orig_mins


class ReminderAndSplashWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_prayer_popup_animates_and_dismisses_cleanly(self):
        tz = dt.timezone(dt.timedelta(hours=5))
        now = dt.datetime(2026, 12, 16, 14, 31, tzinfo=tz)
        cache = PrayerReminderLogicTests._sample_cache(now)
        reminder = find_due_prayer_reminder(cache, now=now, lead_minutes=10)
        popup = PrayerReminderPopup()
        popup.setAttribute(Qt.WA_DontShowOnScreen)
        popup.present(reminder)
        QTest.qWait(520)
        self.assertEqual((popup.width(), popup.height()), (520, 108))
        self.assertIn('До Асра', popup.title_label.text())
        popup.dismiss_animated()
        QTest.qWait(320)
        self.assertFalse(popup.isVisible())
        popup.deleteLater()

    def test_bismillah_splash_plays_and_fires_callback(self):
        splash = BismillahSplash()
        splash.setAttribute(Qt.WA_DontShowOnScreen)
        done = []
        splash.play(on_finished=lambda: done.append(True), duration_ms=260)
        self.assertEqual(done, [])
        QTest.qWait(650)
        self.assertEqual(done, [True])
        self.assertFalse(splash.isVisible())
        splash.deleteLater()


if __name__ == '__main__':
    unittest.main()
