import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QScrollArea

from annie.focus_audio import (
    AMBIENT_SOUNDS,
    AmbientNoiseSynthesizer,
    AmbientSoundEngine,
)
from annie.gui.study_timer import StudyTimerPage
from annie.study_sessions import StudyStore


class _DummyStream:
    def __init__(self, **_kwargs):
        self.started = False
        self.stopped = False
        self.closed = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def close(self):
        self.closed = True


class FocusAudioUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_synthesizer_produces_finite_bounded_stereo_for_all_modes(self):
        synth = AmbientNoiseSynthesizer(sample_rate=22050, seed=42)
        off_buf = synth.generate(512, 'off', target_gain=0.4)
        self.assertEqual(off_buf.shape, (512, 2))
        self.assertTrue(np.allclose(off_buf, 0.0))

        for mode, _ in AMBIENT_SOUNDS:
            if mode == 'off':
                continue
            synth.reset()
            blk1 = synth.generate(1024, mode, target_gain=0.35)
            blk2 = synth.generate(1024, mode, target_gain=0.35)
            for blk in (blk1, blk2):
                self.assertEqual(blk.shape, (1024, 2))
                self.assertEqual(blk.dtype, np.float32)
                self.assertTrue(np.all(np.isfinite(blk)))
                self.assertLessEqual(float(np.max(np.abs(blk))), 0.95)
            rms = float(np.sqrt(np.mean(blk2 ** 2)))
            self.assertGreater(rms, 0.002, msg=f'Mode {mode} produced near-silent audio')
            self.assertGreater(float(np.max(np.abs(blk2[:, 0] - blk2[:, 1]))), 1e-4)

    def test_engine_dry_run_mock_stream_and_error_fallback(self):
        created = []

        def ok_factory(**kwargs):
            s = _DummyStream(**kwargs)
            created.append(s)
            return s

        engine = AmbientSoundEngine(stream_factory=ok_factory, dry_run=False)
        self.assertEqual(engine.set_volume(140), 100)
        self.assertEqual(engine.set_volume(-10), 0)
        self.assertEqual(engine.set_volume(42), 42)

        self.assertTrue(engine.set_mode('rain'))
        self.assertTrue(engine.is_playing)
        self.assertEqual(engine.mode, 'rain')
        self.assertEqual(len(created), 1)
        self.assertTrue(created[0].started)

        self.assertEqual(engine.toggle(), 'off')
        self.assertFalse(engine.is_playing)
        self.assertTrue(created[0].stopped)
        self.assertTrue(created[0].closed)

        self.assertEqual(engine.toggle(), 'rain')
        self.assertTrue(engine.is_playing)
        engine.stop()
        self.assertFalse(engine.is_playing)

        def failing_factory(**_kwargs):
            raise RuntimeError('No audio device available')

        bad = AmbientSoundEngine(stream_factory=failing_factory, dry_run=False)
        self.assertFalse(bad.set_mode('brown'))
        self.assertFalse(bad.is_playing)
        self.assertEqual(bad.mode, 'off')
        self.assertIn('No audio device', bad.last_error)

    def test_config_persists_ambient_sound_and_volume(self):
        from annie import config as cfg

        orig_sound = cfg.FOCUS_AMBIENT_SOUND
        orig_vol = cfg.FOCUS_AMBIENT_VOLUME
        try:
            with TemporaryDirectory() as td, \
                 patch.object(cfg, 'SETTINGS_FILE', str(Path(td) / 'annie_settings.json')), \
                 patch.object(cfg, 'SECRETS_FILE', str(Path(td) / 'accounts.dpapi')):
                cfg.FOCUS_AMBIENT_SOUND = 'pink'
                cfg.FOCUS_AMBIENT_VOLUME = 64
                cfg.save_settings()
                saved = json.loads((Path(td) / 'annie_settings.json').read_text(encoding='utf-8'))
                self.assertEqual(saved['focus_ambient_sound'], 'pink')
                self.assertEqual(saved['focus_ambient_volume'], 64)

                cfg.FOCUS_AMBIENT_SOUND = 'off'
                cfg.FOCUS_AMBIENT_VOLUME = 10
                cfg.load_settings()
                self.assertEqual(cfg.FOCUS_AMBIENT_SOUND, 'pink')
                self.assertEqual(cfg.FOCUS_AMBIENT_VOLUME, 64)
        finally:
            cfg.FOCUS_AMBIENT_SOUND = orig_sound
            cfg.FOCUS_AMBIENT_VOLUME = orig_vol

    def test_study_timer_page_ambient_controls_prayer_nudge_and_compact_layout(self):
        from annie import config as cfg

        orig_sound = cfg.FOCUS_AMBIENT_SOUND
        orig_vol = cfg.FOCUS_AMBIENT_VOLUME
        try:
            with TemporaryDirectory() as td, \
                 patch.object(cfg, 'SETTINGS_FILE', str(Path(td) / 'annie_settings.json')), \
                 patch.object(cfg, 'SECRETS_FILE', str(Path(td) / 'accounts.dpapi')):
                store = StudyStore(Path(td) / 'study.db')
                subj = store.add_subject('CSCI 231')
                engine = AmbientSoundEngine(dry_run=True)
                page = StudyTimerPage(store=store, audio_engine=engine)
                page.setAttribute(Qt.WA_DontShowOnScreen)
                page.resize(640, 500)
                page.show()
                self.app.processEvents()
                try:
                    # Cold boot must never auto-play ambient sound unexpectedly
                    self.assertFalse(engine.is_playing)
                    self.assertTrue(page.ambient_buttons['off'].isChecked())

                    events = []
                    page.focus_state_changed.connect(events.append)

                    page.ambient_buttons['brown'].click()
                    self.assertTrue(engine.is_playing)
                    self.assertEqual(engine.mode, 'brown')
                    self.assertTrue(events and events[-1]['ambient_playing'])
                    self.assertEqual(events[-1]['ambient_mode'], 'brown')

                    page.set_ambient_volume(58)
                    self.assertEqual(page.ambient_volume_label.text(), '58%')
                    self.assertEqual(cfg.FOCUS_AMBIENT_VOLUME, 58)

                    # Start focus session + set prayer break nudge
                    page.subject_picker.setCurrentIndex(page.subject_picker.findData(subj['id']))
                    page.start_button.click()
                    page.set_prayer_nudge_override('☾ Asr in 9 min — wrap up & make wudu', 'Asr 9m')
                    state = page.current_focus_state()
                    self.assertTrue(state['active'])
                    self.assertTrue(state['running'])
                    self.assertEqual(state['subject'], 'CSCI 231')
                    self.assertEqual(state['prayer_nudge'], 'Asr 9m')
                    self.assertTrue(page.prayer_nudge_badge.isVisible())

                    # Compact 640x500 must fit cleanly with no horizontal overflow
                    page.resize(640, 500)
                    self.app.processEvents()
                    scroll = page.findChild(QScrollArea)
                    self.assertIsNotNone(scroll)
                    self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)

                    # Stopping background must stop ambient sound cleanly
                    page.stop_background()
                    self.assertFalse(engine.is_playing)
                    self.assertTrue(page.ambient_buttons['off'].isChecked())
                finally:
                    page.stop_background()
                    page.close()
                    page.deleteLater()
                    self.app.processEvents()
        finally:
            cfg.FOCUS_AMBIENT_SOUND = orig_sound
            cfg.FOCUS_AMBIENT_VOLUME = orig_vol


if __name__ == '__main__':
    unittest.main()
