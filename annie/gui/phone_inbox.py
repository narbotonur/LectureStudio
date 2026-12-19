"""Receive a file from another device and open or import it."""
from PyQt5.QtCore import QTimer, Qt, QUrl
from PyQt5.QtGui import QDesktopServices, QImage, QPixmap
from PyQt5.QtWidgets import (QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QListWidget,
                             QListWidgetItem, QVBoxLayout)

from annie.gui.animations import animate_dialog_in
from annie.gui.design import apply_theme, button, label, role
from annie.phone_inbox import AUDIO_EXTENSIONS, PhoneInbox, incoming_files, private_interfaces


def _qr_code(url):
    import qrcode

    code = qrcode.QRCode(border=4)
    code.add_data(url)
    matrix = code.get_matrix()
    bitmap = QImage(len(matrix), len(matrix), QImage.Format_RGB32)
    for y, line in enumerate(matrix):
        for x, dark in enumerate(line):
            bitmap.setPixel(x, y, 0xFF000000 if dark else 0xFFFFFFFF)
    return QPixmap.fromImage(bitmap.scaled(220, 220, Qt.KeepAspectRatio, Qt.FastTransformation))


class PhoneInboxDialog(QDialog):
    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root, self.receiver, self.selected = root, None, None
        self._paths = None
        self.setWindowTitle('Phone file inbox')
        self.resize(620, 630)
        layout = QVBoxLayout(self)
        layout.addWidget(label('Phone file inbox', 'title'))
        detail = label('Use the same trusted Wi-Fi or hotspot. Start receiving, then scan the code with your phone.')
        detail.setWordWrap(True)
        layout.addWidget(detail)
        row = QHBoxLayout()
        self.interface = QComboBox()
        self.interface.setAccessibleName('Desktop LAN address')
        self.interface.addItems(private_interfaces())
        row.addWidget(self.interface, 1)
        self.toggle = button('Start receiving', self._toggle, 'primary')
        self.toggle.setEnabled(bool(self.interface.count()))
        row.addWidget(self.toggle)
        layout.addLayout(row)
        self.qr_card = QFrame()
        self.qr_card.setStyleSheet('QFrame { background: #ffffff; border-radius: 16px; color: #0f172a; } QLabel { color: #0f172a; background: transparent; }')
        qr_box = QVBoxLayout(self.qr_card)
        qr_box.setContentsMargins(16, 16, 16, 14)
        qr_box.setSpacing(8)
        self.code = label('')
        qr_box.addWidget(self.code, alignment=Qt.AlignCenter)
        self.link = label('')
        self.link.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.link.setTextFormat(Qt.PlainText)
        qr_box.addWidget(self.link, alignment=Qt.AlignCenter)
        self.qr_card.hide()
        layout.addWidget(self.qr_card, alignment=Qt.AlignCenter)
        self.copy_link = button('Copy link', self._copy)
        self.copy_link.hide()
        layout.addWidget(self.copy_link, alignment=Qt.AlignCenter)
        self.status = label('No private IPv4 address found.' if not self.interface.count() else '')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.files = QListWidget()
        self.files.setAccessibleName('Received files')
        self.files.currentItemChanged.connect(self._selection)
        self.files.itemDoubleClicked.connect(lambda *_: self._open())
        layout.addWidget(self.files, 1)
        row = QHBoxLayout()
        self.open = button('Open file', self._open)
        self.import_audio = button('Transcribe recording', self._transcribe)
        self.practice = button('Use for practice', lambda: self._choose('practice'))
        for widget in (self.open, self.import_audio, self.practice):
            row.addWidget(widget)
        row.addStretch()
        row.addWidget(button('Close', self.reject))
        layout.addLayout(row)
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self._refresh)
        self.timer.start()
        self._refresh()
        self._selection()
        apply_theme(self)

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)

    def _toggle(self):
        if self.receiver:
            self._stop()
            return
        try:
            self.receiver = PhoneInbox(self.root, self.interface.currentText())
        except (OSError, ValueError) as exc:
            self.status.setText(f'Could not start the receiver. {exc}')
            return
        self.toggle.setText('Stop receiving')
        self.interface.setEnabled(False)
        self.link.setText(self.receiver.url)
        self.link.show()
        self.code.setPixmap(_qr_code(self.receiver.url))
        self.code.show()
        self.qr_card.show()
        self.copy_link.show()
        self._refresh()

    def _stop(self, expired=False):
        if self.receiver:
            self.receiver.stop()
            self.receiver = None
        self.qr_card.hide()
        self.code.hide()
        self.copy_link.hide()
        self.link.hide()
        self.toggle.setText('Start receiving')
        self.interface.setEnabled(True)
        self.status.setText('Link expired. Start receiving to get a new code.' if expired else 'Receiver stopped.')

    def _copy(self):
        if self.receiver:
            QApplication.clipboard().setText(self.receiver.url)

    def _refresh(self):
        if self.receiver:
            seconds = self.receiver.remaining()
            if seconds:
                self.status.setText(f'Receiving over local HTTP · {seconds // 60}:{seconds % 60:02} remaining')
            else:
                self._stop(expired=True)
        try:
            paths = incoming_files(self.root)
        except OSError as exc:
            self.status.setText(f'Could not read received files. {exc}')
            return
        if paths != self._paths:
            selected = self._file()
            self.files.clear()
            for path in paths:
                item = QListWidgetItem(path.name)
                item.setData(Qt.UserRole, path)
                self.files.addItem(item)
                if path == selected:
                    self.files.setCurrentItem(item)
            if paths and self.files.currentRow() < 0:
                self.files.setCurrentRow(0)
            self._paths = paths

    def _file(self):
        item = self.files.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _selection(self, *_):
        path = self._file()
        self.open.setEnabled(bool(path))
        self.import_audio.setEnabled(bool(path and path.suffix.lower() in AUDIO_EXTENSIONS))
        self.practice.setEnabled(bool(path and path.suffix.lower() in ('.pdf', '.pptx', '.docx', '.txt', '.md')))

    def _open(self):
        path = self._file()
        if path and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.status.setText('Could not open this file.')

    def _choose(self, mode):
        path = self._file()
        if path:
            self.selected = mode, path
            self.accept()

    def _transcribe(self):
        self._choose('audio')

    def done(self, result):
        self.timer.stop()
        self._stop()
        super().done(result)
