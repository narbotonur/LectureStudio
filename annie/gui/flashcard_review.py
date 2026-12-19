"""Local flashcard review dialog with Calm Glass styling and FSRS intervals."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from annie.flashcard_review import (
    CardReviews,
    is_cloze_text,
    render_cloze_back,
    render_cloze_front,
)
from annie.gui.animations import animate_dialog_in, pulse_flip
from annie.gui.design import apply_theme, label, role


class FlashcardSession(QDialog):
    def __init__(self, root, parent=None, deck_id=None):
        super().__init__(parent)
        self.resize(610, 440)
        self.setWindowTitle('Review flashcards')
        self.store = CardReviews(root)
        self.queue = iter(list(self.store.due(deck_id=deck_id)))

        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(12)

        self.stage = role(QFrame(), 'flashcardStage')
        st = QVBoxLayout(self.stage)
        st.setContentsMargins(18, 16, 18, 16)
        st.setSpacing(10)

        head = QHBoxLayout()
        self.source = label('', 'muted')
        self.source.setTextFormat(Qt.PlainText)
        self.side_pill = role(QLabel('Question'), 'pillAccent')
        head.addWidget(self.side_pill)
        head.addWidget(self.source, 1)
        st.addLayout(head)

        self.front = label('', 'flashcardText')
        self.back = label('', 'section')
        for field in (self.front, self.back):
            field.setTextFormat(Qt.PlainText)
            field.setWordWrap(True)
            field.setTextInteractionFlags(Qt.TextSelectableByMouse)
            st.addWidget(field)
        st.addStretch(1)
        box.addWidget(self.stage, 1)

        self.status = label('', 'muted')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        box.addWidget(self.status)

        self.reveal = role(QPushButton('Show answer (Space)'), 'primary')
        self.reveal.setFixedHeight(38)
        self.reveal.setCursor(Qt.PointingHandCursor)
        self.reveal.clicked.connect(self._show_answer)
        box.addWidget(self.reveal)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.rating_buttons = []
        self._rating_labels = ((1, 'Again', 'pillDanger'), (2, 'Hard', 'pillWarn'),
                               (3, 'Good', 'primary'), (4, 'Easy', 'pillAccent'))
        for rating, text, btn_role in self._rating_labels:
            button = role(QPushButton(text), btn_role)
            button.setMinimumHeight(38)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _, choice=rating: self._rate(choice))
            self.rating_buttons.append(button)
            row.addWidget(button, 1)
        box.addLayout(row)
        self._next()
        apply_theme(self)

    def _next(self):
        self.active = next(self.queue, None)
        self.source.setText(self.active['title'] if self.active else '')
        if self.active:
            raw_front = self.active['front']
            text = render_cloze_front(raw_front) if is_cloze_text(raw_front) else raw_front
            self.front.setText(text)
        else:
            self.front.setText('No flashcards are due.')
        self.back.clear()
        self.side_pill.setText('Question')
        self.reveal.setEnabled(self.active is not None)
        for (_, base, _), button in zip(self._rating_labels, self.rating_buttons):
            button.setText(base)
            button.setEnabled(False)

    def _show_answer(self):
        if not self.active:
            return
        raw_front = self.active['front']
        ans = render_cloze_back(raw_front) if is_cloze_text(raw_front) else self.active['back']
        self.back.setText(ans)
        self.side_pill.setText('Answer')
        self.reveal.setEnabled(False)
        try:
            previews = self.store.preview_intervals(self.active['id'])
        except Exception:
            previews = {}
        for (rating, base, _), button in zip(self._rating_labels, self.rating_buttons):
            interval = previews.get(rating)
            button.setText(f'{base} · {interval}' if interval else base)
            button.setEnabled(True)
        pulse_flip(self.stage)

    def _rate(self, choice):
        try:
            due = self.store.rate(self.active['id'], choice)
        except (ImportError, OSError, ValueError) as exc:
            self.status.setText(f'Could not save the review: {exc}')
            return
        self.status.setText(f'Next review {due.astimezone():%d %b, %H:%M}.')
        self._next()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Space and self.reveal.isEnabled():
            self._show_answer()
            return
        if not self.reveal.isEnabled() and key in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4):
            idx = key - Qt.Key_1
            if 0 <= idx < len(self.rating_buttons) and self.rating_buttons[idx].isEnabled():
                self._rate(idx + 1)
                return
        super().keyPressEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)
