"""Offline release diagnostics; no microphone capture or cloud requests."""
import json
from pathlib import Path
import subprocess
import sys


def check(condition, message):
    # These checks must remain active in optimized frozen builds.
    if not condition:
        raise RuntimeError(message)


def run(check_secrets=True):
    from annie import config as cfg
    from annie.secure_storage import read_secret, write_secret, delete_secret
    from annie.calendar_service import is_connected
    from fsrs import Card, Rating, Scheduler
    import faster_whisper
    import ctranslate2
    import av
    import onnxruntime
    import soundcard
    from google import genai
    from googleapiclient.discovery import build_from_document
    from googleapiclient.discovery_cache import get_static_doc
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication
    from annie.gui.studio_setup import StudioSetup
    from annie.gui.meeting_window import MeetingWindow
    from annie.gui.studio_dock import StudioDock
    from annie.study_sessions import StudyStore
    from annie.meta_voice import MetaVoiceBackend
    from annie.meta_client import MetaClient
    from annie.gui.lecture_ink import SlidePages
    from annie.gui.phone_inbox import _qr_code
    from pypdf import PdfWriter
    from websockets.sync.client import connect

    check(not cfg.GEMINI_API_KEY and not cfg.GROQ_API_KEY and not cfg.META_API_KEY, 'Fresh profile contains an API key')
    check(not cfg.LIBCAL_EMAIL and not is_connected(), 'Fresh profile contains an account')
    if check_secrets:
        secret = Path(cfg.DATA_DIR) / 'diagnostic.dpapi'
        try:
            write_secret(secret, {'test': 'not-a-real-credential'})
            check(read_secret(secret)['test'] == 'not-a-real-credential', 'Secret roundtrip failed')
            check(b'not-a-real-credential' not in secret.read_bytes(), 'Secret stored in plaintext')
        finally:
            delete_secret(secret)
    native_checks = []
    if sys.platform == 'darwin':
        import AppKit
        import Quartz
        import AVFoundation
        from keyring.backends.macOS import Keyring
        from annie.macos_audio import check_helper
        result = subprocess.run([str(check_helper()), '--self-test'], capture_output=True,
                                text=True, encoding='utf-8', check=True, timeout=15)
        capabilities = json.loads(result.stdout)
        check(capabilities.get('type') == 'capabilities' and capabilities.get('system_audio') is True,
              'ScreenCaptureKit helper is missing system-audio support')
        native_checks = ['native-Mac-imports', 'ScreenCaptureKit-helper-link-and-protocol']
    check(get_static_doc('calendar', 'v3'), 'Calendar discovery document missing')
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    setup = StudioSetup()
    setup.setAttribute(Qt.WA_DontShowOnScreen)
    setup.show()
    app.processEvents()
    check(setup.key.text() == '', 'Setup inherited a key')
    setup.close()
    window = MeetingWindow()
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.show()
    app.processEvents()
    check(window.stack.count() == 18 and window.home_page.isVisibleTo(window), 'Studio home or workspace missing')
    window._switch_tab(5)
    from annie.graph_lab import run_lab
    experiment = run_lab({'nodes': ['A', 'B', 'C'], 'directed': True, 'start': 'A', 'target': 'C',
        'edges': [{'source': 'A', 'target': 'C', 'weight': 10},
                  {'source': 'A', 'target': 'B', 'weight': 1},
                  {'source': 'B', 'target': 'C', 'weight': 1}]}, weighted=True)
    check(experiment['bfs_cost'] == 10 and experiment['shortest_cost'] == 2,
          'Executable lecture graph engine failed')
    window._switch_tab(11)
    check(not window.study_page.store.history(), 'Fresh profile contains study history')
    old_archive = Path(cfg.DATA_DIR) / 'previous-lecture.json'
    old_archive.write_text(json.dumps({'version': 1, 'source_name': 'Archive fixture',
        'segments': [{'start': 1, 'end': 2, 'text': 'Saved test segment'}],
        'complete': True, 'course': 'Fixture course'}), encoding='utf-8')
    check(window._open_lecture_path(old_archive), 'Could not open the old transcript format')
    window.notes_area.setPlainText('Edited fixture notes')
    check(window._save_active_lecture(), 'Could not save the migrated lecture')
    from annie.lecture_archive import archive_path, load_transcript
    reloaded = load_transcript(archive_path(cfg.DATA_DIR, window._lecture['id']))
    check(reloaded['notes'] == 'Edited fixture notes' and reloaded['segments'][0]['text'] == 'Saved test segment',
          'Saved lecture did not survive a profile migration')
    check('Practice from sources…' in window.lecture_tools.commands
          and 'Personal budget…' in window.settings_page.commands, 'Practice or personal tools are missing')
    slides = Path(cfg.DATA_DIR) / 'diagnostic-slides.pdf'
    writer = PdfWriter()
    writer.add_blank_page(250, 160)
    writer.write(slides)
    pages = SlidePages(slides)
    try:
        check(not pages.render(0).isNull(), 'PDF annotation renderer is unavailable')
    finally:
        pages.close()
    check(not _qr_code('http://127.0.0.1:12345/example/').isNull(), 'Phone transfer QR renderer failed')
    _, review = Scheduler().review_card(Card(), Rating.Good)
    check(review.rating == Rating.Good, 'Flashcard scheduler failed')
    from annie.focus_audio import AmbientSoundEngine
    audio = AmbientSoundEngine(dry_run=True)
    check(audio.set_mode('brown') and audio.is_playing, 'Ambient focus audio engine failed')
    audio.stop()
    window._switch_tab(16)
    window._switch_tab(17)
    window.close()
    dock = StudioDock()
    check((Path(__file__).parent / 'gui/assets/portals/moodle-symbol.svg').is_file(), 'Dock asset missing')
    dock.hide_immediately()
    app.processEvents()
    print(json.dumps({'status': 'ok', 'checks': ['fresh-profile', 'calendar-discovery',
          'Whisper-backend-imports', 'Meta-adapter-imports', 'setup-window', 'Studio-home-and-workspaces',
          'executable-graph-engine', 'dock-assets', 'lecture-archive-v1-to-v2', 'offline-flashcards',
          'practice-and-personal-tools', 'PDF-annotation-renderer', 'phone-transfer-QR'] + native_checks +
          (['native-secret-storage'] if check_secrets else []),
          'skipped': [] if check_secrets else ['native-secret-storage (noninteractive build check)']}))
    return 0
