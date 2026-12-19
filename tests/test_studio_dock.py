import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PyQt5.QtCore import QCoreApplication, QEvent, QPoint, QRect, QSize, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from annie.gui.studio_dock import StudioDock


class DockBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.dock = StudioDock()
        self.dock.setAttribute(Qt.WA_DontShowOnScreen)
        self.dock.present()
        QTest.qWait(500)

    def tearDown(self):
        self.dock.hide_immediately()
        self.dock.deleteLater()
        self.app.processEvents()

    def test_three_seconds_away_collapses_and_click_expands_without_opening_studio(self):
        restored = []
        self.dock.restore_requested.connect(lambda: restored.append(True))
        with patch('annie.gui.studio_dock.QCursor.pos', return_value=QPoint(-10000, -10000)):
            self.dock.leaveEvent(QEvent(QEvent.Leave))
            self.assertEqual(self.dock._collapse_timer.interval(), 3000)
            QTest.qWait(2100)
            self.assertFalse(self.dock._compact)
            # Exercise the timeout deterministically. macOS CI may defer the
            # off-screen window's timer while its opening animation settles.
            self.dock._collapse_timer.stop()
            self.dock._collapse_if_away()
            QTest.qWait(400)
        self.assertTrue(self.dock._compact)
        # Cocoa can enforce a slightly wider native-window minimum. Verify the
        # geometry target owned by the dock rather than the decorated result.
        self.assertEqual(self.dock._saved_geometry.width(), 68)
        self.assertFalse(self.dock.links_panel.isVisible())
        self.assertFalse(self.dock.restore_button.isVisible())
        self.dock.enterEvent(QEvent(QEvent.Enter))
        self.assertTrue(self.dock._compact)  # Hover alone must not expand it.
        QTest.mouseClick(self.dock, Qt.LeftButton, pos=self.dock.rect().center())
        QTest.qWait(400)
        self.assertFalse(self.dock._compact)
        self.assertTrue(self.dock.links_panel.isVisible())
        self.assertEqual(restored, [])

    def test_hover_cancels_pending_collapse(self):
        self.dock.leaveEvent(QEvent(QEvent.Leave))
        self.assertTrue(self.dock._collapse_timer.isActive())
        self.dock.enterEvent(QEvent(QEvent.Enter))
        self.assertFalse(self.dock._collapse_timer.isActive())
        self.assertFalse(self.dock._compact)

    def test_side_edges_and_corners_snap_vertical_and_remain_anchored(self):
        area = QRect(0, 0, 1920, 1080)
        for rect, edge in ((QRect(15, 12, 550, 148), 'left'),
                           (QRect(1350, 12, 550, 148), 'right'),
                           (QRect(15, 910, 550, 148), 'left'),
                           (QRect(1350, 910, 550, 148), 'right')):
            self.assertEqual(StudioDock.edge_for(rect, area), edge)
        with patch.object(self.dock, '_screen_area', return_value=area):
            self.dock.setGeometry(1350, 910, 550, 148)
            self.dock._transition_layout(adapt_edge=True)
            QTest.qWait(400)
            self.assertTrue(self.dock._vertical)
            self.assertEqual(self.dock.geometry().right(), area.right() - 6)
            self.assertEqual(self.dock.geometry().bottom(), area.bottom() - 6)
            self.dock._compact = True
            self.dock._transition_layout()
            QTest.qWait(400)
            self.dock.set_recording(True)
            QTest.qWait(400)
            self.assertEqual((self.dock.width(), self.dock.height()), (68, 178))
            self.assertTrue(self.dock.meter.isVisible())
            self.assertEqual(self.dock.geometry().right(), area.right() - 6)
            self.assertEqual(self.dock.geometry().bottom(), area.bottom() - 6)
            self.dock.expand()
            QTest.qWait(400)
            self.assertEqual(self.dock.geometry().right(), area.right() - 6)
            self.assertEqual(self.dock.geometry().bottom(), area.bottom() - 6)

    def test_top_bottom_are_horizontal_and_snap(self):
        area = QRect(-1920, 0, 1920, 1080)
        with patch.object(self.dock, '_screen_area', return_value=area):
            for y, edge in ((12, 'top'), (910, 'bottom')):
                self.dock.setGeometry(-1400, y, 550, 148)
                self.assertEqual(StudioDock.edge_for(self.dock.geometry(), area), edge)
                self.dock._transition_layout(adapt_edge=True)
                QTest.qWait(400)
                self.assertFalse(self.dock._vertical)
                if edge == 'top':
                    self.assertEqual(self.dock.y(), 6)
                else:
                    self.assertEqual(self.dock.geometry().bottom(), area.bottom() - 6)

    def test_dock_styles_and_harmonic_icon_packs(self):
        from annie.gui.design import STUDIO_THEMES
        from annie.gui.studio_dock import DOCK_ICON_STYLES, DOCK_STYLES, portal_icon

        with patch('annie.gui.studio_dock.QCursor.pos', return_value=QPoint(-10000, -10000)):
            for style_key, _, _ in DOCK_STYLES:
                self.dock.set_dock_style(style_key)
                QTest.qWait(260)
                self.assertEqual(self.dock.dock_style, style_key)
                self.assertTrue(self.dock.links_panel.isVisible())
                self.dock.set_recording(True)
                QTest.qWait(260)
                self.assertTrue(self.dock.meter.isVisible())
                self.dock._collapse_if_away()
                QTest.qWait(260)
                self.assertTrue(self.dock._compact)
                self.dock.expand()
                QTest.qWait(260)
                self.dock.set_recording(False)
                QTest.qWait(260)

        for theme_key in ('midnight', 'paper'):
            pal = STUDIO_THEMES[theme_key]
            for icon_key, _, _ in DOCK_ICON_STYLES:
                self.dock.set_icon_style(icon_key)
                self.assertEqual(self.dock.icon_style, icon_key)
                for portal in ('Moodle', 'Registrar', 'MyNU', 'LibCal'):
                    ic = portal_icon(portal, icon_key, 24, pal)
                    self.assertFalse(ic.isNull())
                    self.assertFalse(ic.pixmap(24, 24).isNull())

    def test_settings_switch_dock_style_and_icon_pack_live_and_persist(self):
        from annie import config as cfg
        from annie.gui import meeting_window

        orig_dock = cfg.DOCK_STYLE
        orig_icon = cfg.DOCK_ICON_STYLE
        try:
            with TemporaryDirectory() as td, \
                 patch.object(cfg, 'SETTINGS_FILE', str(Path(td) / 'annie_settings.json')), \
                 patch.object(cfg, 'SECRETS_FILE', str(Path(td) / 'accounts.dpapi')), \
                 patch.object(meeting_window, 'DATA_DIR', Path(td)), \
                 patch.object(meeting_window.MeetingWindow, '_load_classes'), \
                 patch('annie.updates.UpdateService.start_automatic'), \
                 patch('annie.gui.study_timer.StudyTimerPage.sync_pending'), \
                 patch('annie.platform_support.audio_sources', return_value=[('Mic', 'default')]), \
                 patch('annie.calendar_service.is_connected', return_value=False):
                w = meeting_window.MeetingWindow()
                w._entrance_played = True
                w.setAttribute(Qt.WA_DontShowOnScreen)
                try:
                    w._ensure_mini_dock()
                    w.workspace_buttons[meeting_window.SETTINGS_PAGE].click()
                    w.settings_page.dock_style_buttons['capsule'].click()
                    self.assertEqual(w._mini_dock.dock_style, 'capsule')
                    w.settings_page.dock_icon_buttons['frosted'].click()
                    self.assertEqual(w._mini_dock.icon_style, 'frosted')
                    saved = json.loads((Path(td) / 'annie_settings.json').read_text(encoding='utf-8'))
                    self.assertEqual(saved['dock_style'], 'capsule')
                    self.assertEqual(saved['dock_icon_style'], 'frosted')
                finally:
                    if w._mini_dock is not None:
                        w._mini_dock.hide_immediately()
                    w.close()
                    w.deleteLater()
                    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
                    self.app.processEvents()
        finally:
            cfg.DOCK_STYLE = orig_dock
            cfg.DOCK_ICON_STYLE = orig_icon

    def test_minimized_halo_orb_is_pixel_centered(self):
        with patch('annie.gui.studio_dock.QCursor.pos', return_value=QPoint(-10000, -10000)):
            for style_key in ('velvet', 'compact'):
                self.dock.expand()
                QTest.qWait(260)
                self.dock.set_dock_style(style_key)
                QTest.qWait(260)
                self.dock._collapse_if_away()
                QTest.qWait(320)
                self.app.processEvents()
                self.assertEqual(self.dock._saved_geometry.size(), QSize(68, 68))
                self.assertEqual(self.dock.shell.size(), QSize(56, 56))
                shell_center = self.dock.shell.rect().center()
                mark_center = self.dock.mark.geometry().center()
                self.assertLessEqual(abs(mark_center.x() - shell_center.x()), 1)
                self.assertLessEqual(abs(mark_center.y() - shell_center.y()), 1)

    def test_focus_timer_syncs_to_dock_and_emits_controls(self):
        pause_clicks = []
        amb_clicks = []
        self.dock.focus_toggle_requested.connect(lambda: pause_clicks.append(True))
        self.dock.ambient_toggle_requested.connect(lambda: amb_clicks.append(True))

        self.dock.set_focus_state({
            'active': True,
            'running': True,
            'paused': False,
            'subject': 'CSCI 231',
            'clock': '18:42',
            'fraction': 0.72,
            'prayer_nudge': 'Asr 9m',
            'ambient_mode': 'brown',
            'ambient_playing': True,
        })
        QTest.qWait(300)
        self.assertTrue(self.dock.focus_panel.isVisible())
        self.assertEqual(self.dock.focus_clock_label.text(), '18:42')
        self.assertIn('CSCI 231', self.dock.focus_meta_label.text())
        self.assertIn('Asr 9m', self.dock.focus_meta_label.text())

        QTest.mouseClick(self.dock.focus_pause_btn, Qt.LeftButton)
        QTest.mouseClick(self.dock.focus_ambient_btn, Qt.LeftButton)
        self.assertEqual(len(pause_clicks), 1)
        self.assertEqual(len(amb_clicks), 1)

        with patch('annie.gui.studio_dock.QCursor.pos', return_value=QPoint(-10000, -10000)):
            self.dock._collapse_if_away()
            QTest.qWait(300)
            self.assertTrue(self.dock._compact)
            self.assertEqual(self.dock._saved_geometry.size(), QSize(134, 56))
            self.assertEqual(self.dock.compact_pill_label.text(), '18:42')

            self.dock.set_focus_state({'active': False})
            QTest.qWait(300)
            self.assertEqual(self.dock._saved_geometry.size(), QSize(68, 68))


if __name__ == '__main__':
    unittest.main()
