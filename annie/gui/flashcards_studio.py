"""In-app Flashcards Studio: create decks/cloze cards and solve with FSRS Flip, Type-Answer, Quiz, and Cram."""
from pathlib import Path

from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QBoxLayout,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from annie.flashcard_review import (
    CardReviews,
    cloze_answer_text,
    is_cloze_text,
    parse_cards,
    render_cloze_back,
    render_cloze_front,
)
from annie.gui.animations import (
    GlassInteractiveFrame,
    animate_dialog_in,
    animate_progress,
    pulse_flip,
)
from annie.gui.design import (
    MONO_FONT,
    apply_theme,
    current_palette,
    label,
    role,
    vector_icon,
)
from annie.secure_storage import atomic_write
from annie.student_hub import compute_activity_heatmap


def _wlabel(text, kind=''):
    lbl = label(text, kind)
    lbl.setWordWrap(True)
    lbl.setMinimumWidth(0)
    lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
    return lbl


def _restyle(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _clear_layout(box):
    while box.count():
        item = box.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


def _wrap_cloze_selection(editor):
    cursor = editor.textCursor()
    selected = cursor.selectedText()
    text = editor.toPlainText()
    idx = 1
    while f'{{{{c{idx}::' in text:
        idx += 1
    snippet = selected.strip() or 'term'
    cursor.insertText(f'{{{{c{idx}::{snippet}}}}}')
    editor.setFocus()


class DeckDialog(QDialog):
    """Create or edit a standalone flashcard deck."""
    def __init__(self, parent=None, deck=None, courses=()):
        super().__init__(parent)
        self.setWindowTitle('Edit deck' if deck else 'New flashcard deck')
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(label('Edit deck' if deck else 'Create flashcard deck', 'title'))

        layout.addWidget(label('Deck name', 'muted'))
        self.name_edit = QLineEdit(deck.get('name', '') if deck else '')
        self.name_edit.setPlaceholderText('e.g., CSCI 231 · Midterm 2 Recursion')
        self.name_edit.setMaxLength(100)
        layout.addWidget(self.name_edit)

        layout.addWidget(label('Course (optional)', 'muted'))
        self.course_combo = QComboBox()
        self.course_combo.setEditable(True)
        self.course_combo.addItem('')
        for course in courses:
            if course:
                self.course_combo.addItem(course)
        if deck and deck.get('course'):
            self.course_combo.setCurrentText(deck['course'])
        layout.addWidget(self.course_combo)

        layout.addWidget(label('Description (optional)', 'muted'))
        self.desc_edit = QLineEdit(deck.get('description', '') if deck else '')
        self.desc_edit.setPlaceholderText('Key topics or chapters covered')
        self.desc_edit.setMaxLength(300)
        layout.addWidget(self.desc_edit)

        self.error_lbl = label('', 'muted')
        self.error_lbl.hide()
        layout.addWidget(self.error_lbl)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        apply_theme(self)

    def _accept(self):
        if not self.name_edit.text().strip():
            self.error_lbl.setText('Enter a deck name.')
            self.error_lbl.show()
            return
        self.accept()

    def values(self):
        return (
            self.name_edit.text().strip(),
            self.course_combo.currentText().strip(),
            self.desc_edit.text().strip(),
        )

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)


class CardEditorDialog(QDialog):
    """Create or edit a basic or Cloze flashcard."""
    def __init__(self, parent=None, decks=(), card=None, default_deck_id=None, initial_front='', initial_back=''):
        super().__init__(parent)
        self.setWindowTitle('Edit flashcard' if card else 'New flashcard')
        self.setMinimumSize(480, 420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(8)
        layout.addWidget(label('Edit flashcard' if card else 'Create flashcard', 'title'))

        deck_row = QHBoxLayout()
        deck_row.addWidget(label('Deck:', 'muted'))
        self.deck_combo = QComboBox()
        for d in decks:
            if d.get('source') == 'custom':
                self.deck_combo.addItem(d['name'], d['id'])
        target_id = card.get('deck_id') if card else default_deck_id
        if target_id:
            idx = self.deck_combo.findData(target_id)
            if idx >= 0:
                self.deck_combo.setCurrentIndex(idx)
        deck_row.addWidget(self.deck_combo, 1)
        layout.addLayout(deck_row)

        f_head = QHBoxLayout()
        f_head.addWidget(label('Front / Question (supports {{c1::cloze}})', 'muted'), 1)
        cloze_btn = role(QPushButton('{{ Cloze }}'), 'chip')
        cloze_btn.setToolTip('Wrap selected text in {{c1::...}} fill-in-the-blank syntax')
        f_head.addWidget(cloze_btn)
        layout.addLayout(f_head)

        self.front_edit = QPlainTextEdit()
        self.front_edit.setPlainText(card.get('front', '') if card else initial_front)
        self.front_edit.setPlaceholderText('Question prompt, or use {{c1::answer}} for Cloze fill-in-the-blank')
        self.front_edit.setMinimumHeight(86)
        layout.addWidget(self.front_edit)
        cloze_btn.clicked.connect(lambda: _wrap_cloze_selection(self.front_edit))

        layout.addWidget(label('Back / Answer (auto-filled for Cloze if left blank)', 'muted'))
        self.back_edit = QPlainTextEdit()
        self.back_edit.setPlainText(card.get('back', '') if card else initial_back)
        self.back_edit.setPlaceholderText('Concise explanation, formula, or answer')
        self.back_edit.setMinimumHeight(80)
        layout.addWidget(self.back_edit)

        meta_row = QHBoxLayout()
        self.hint_edit = QLineEdit(card.get('hint', '') if card else '')
        self.hint_edit.setPlaceholderText('Hint (optional)')
        self.tags_edit = QLineEdit(card.get('tags', '') if card else '')
        self.tags_edit.setPlaceholderText('Tags (space-separated)')
        meta_row.addWidget(self.hint_edit, 1)
        meta_row.addWidget(self.tags_edit, 1)
        layout.addLayout(meta_row)

        self.error_lbl = label('', 'muted')
        self.error_lbl.hide()
        layout.addWidget(self.error_lbl)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        apply_theme(self)

    def _accept(self):
        front = self.front_edit.toPlainText().strip()
        back = self.back_edit.toPlainText().strip()
        if not front:
            self.error_lbl.setText('Enter a question or Cloze statement on the front.')
            self.error_lbl.show()
            return
        if not back and not (is_cloze_text(front) and cloze_answer_text(front)):
            self.error_lbl.setText('Enter an answer on the back (or wrap a word in {{c1::...}}).')
            self.error_lbl.show()
            return
        self.accept()

    def values(self):
        return {
            'deck_id': self.deck_combo.currentData(),
            'front': self.front_edit.toPlainText().strip(),
            'back': self.back_edit.toPlainText().strip(),
            'hint': self.hint_edit.text().strip(),
            'tags': self.tags_edit.text().strip(),
        }

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)


class _ModeStack(QStackedWidget):
    """Sizes strictly to the active view (Browser vs Arena) so outer QScrollArea scrolls cleanly."""

    def hasHeightForWidth(self):
        cur = self.currentWidget()
        return cur.hasHeightForWidth() if cur is not None else super().hasHeightForWidth()

    def heightForWidth(self, width):
        cur = self.currentWidget()
        if cur is not None:
            h = cur.heightForWidth(width) if cur.hasHeightForWidth() else cur.sizeHint().height()
            return max(h, cur.minimumSizeHint().height())
        return super().heightForWidth(width)

    def sizeHint(self):
        cur = self.currentWidget()
        if cur is None:
            return super().sizeHint()
        w = max(360, self.width())
        h = self.heightForWidth(w)
        return QSize(cur.sizeHint().width(), max(h, cur.sizeHint().height()))

    def minimumSizeHint(self):
        cur = self.currentWidget()
        if cur is None:
            return super().minimumSizeHint()
        w = max(360, self.width())
        return QSize(0, max(0, self.heightForWidth(w)))


class FlashcardsStudioPage(QWidget):
    """Unified Calm Glass 2.0 deck manager, Cloze/Basic card maker, and 4-mode Solving Arena."""

    cards_changed = pyqtSignal()
    open_lecture_requested = pyqtSignal(str)

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = Path(root)
        self.store = CardReviews(self.root)
        self._selected_deck_id = None  # None means All Due / All Decks overview
        self._arena_queue = []
        self._arena_index = 0
        self._arena_mode = 'due'      # 'due' | 'cram' | 'weak'
        self._study_mode = 'flip'     # 'flip' | 'type' | 'quiz'
        self._flipped = False
        self._missed = []
        self._undo_stack = []
        self._session_reviewed = 0
        self._session_correct = 0
        self._quiz_answered = False
        self._type_checked = False
        self._type_suggested_rating = 3

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 2, 6, 12)
        outer.setSpacing(12)

        # Header
        self._head_box = QBoxLayout(QBoxLayout.LeftToRight)
        self._head_box.setSpacing(8)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(label('Flashcards Studio', 'title'))
        title_col.addWidget(_wlabel('Create basic or {{c1::cloze}} cards, and solve with FSRS spaced repetition, typing, or quizzes.', 'muted'))
        self._head_box.addLayout(title_col, 1)

        head_btns = QHBoxLayout()
        head_btns.setSpacing(6)
        self.new_deck_btn = role(QPushButton('+ New deck'), 'primary')
        self.new_deck_btn.setCursor(Qt.PointingHandCursor)
        self.new_deck_btn.clicked.connect(self._create_deck)
        self.new_card_btn = role(QPushButton('+ Add card'), 'pillAccent')
        self.new_card_btn.setCursor(Qt.PointingHandCursor)
        self.new_card_btn.clicked.connect(lambda: self.open_new_card_dialog())
        self.import_btn = role(QPushButton('Import TSV'), 'quiet')
        self.import_btn.clicked.connect(self._import_tsv)
        self.export_btn = role(QPushButton('Export TSV'), 'quiet')
        self.export_btn.clicked.connect(self._export_tsv)
        for btn in (self.new_deck_btn, self.new_card_btn, self.import_btn, self.export_btn):
            head_btns.addWidget(btn)
        head_btns.addStretch(1)
        self._head_box.addLayout(head_btns)
        outer.addLayout(self._head_box)

        # 4 KPI Cards
        self._kpi_layout = QHBoxLayout()
        self._kpi_layout.setSpacing(10)
        self.kpi_due = self._make_kpi('Due today', '0', 'kpiAccentCard', 'kpiAccentVal')
        self.kpi_total = self._make_kpi('Total cards', '0', 'kpiSuccessCard', 'kpiAccentVal')
        self.kpi_mastered = self._make_kpi('Mastered', '0', 'kpiSuccessCard', 'kpiSuccessVal')
        self.kpi_streak = self._make_kpi('Review streak', '0 days', 'kpiAccentCard', 'kpiSuccessVal')
        outer.addLayout(self._kpi_layout)

        # Browser vs Arena stacked views
        self.mode_stack = _ModeStack()
        self.mode_stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        outer.addWidget(self.mode_stack, 1)

        self._build_browser_view()
        self._build_arena_view()

        self.setFocusPolicy(Qt.StrongFocus)
        self.reload()

    def _make_kpi(self, title_txt, val_txt, card_role, val_role):
        box = role(QFrame(), card_role)
        col = QVBoxLayout(box)
        col.setContentsMargins(12, 9, 12, 9)
        col.setSpacing(2)
        col.addWidget(label(title_txt, 'muted'))
        v = label(val_txt, val_role)
        col.addWidget(v)
        self._kpi_layout.addWidget(box, 1)
        return v

    def _build_browser_view(self):
        browser = QWidget()
        self._browser_split = QBoxLayout(QBoxLayout.LeftToRight, browser)
        self._browser_split.setContentsMargins(0, 0, 0, 0)
        self._browser_split.setSpacing(12)

        # Left column: Decks (stretch 5)
        decks_panel = role(QFrame(), 'panel')
        decks_panel.setMinimumWidth(0)
        d_col = QVBoxLayout(decks_panel)
        d_col.setContentsMargins(14, 12, 14, 12)
        d_col.setSpacing(8)
        d_head = QHBoxLayout()
        d_head.addWidget(label('Your decks', 'section'), 1)
        self.due_all_btn = role(QPushButton('Study all due ▶'), 'pillAccent')
        self.due_all_btn.setCursor(Qt.PointingHandCursor)
        self.due_all_btn.clicked.connect(lambda: self.start_study(None, mode='due', study_mode='flip'))
        d_head.addWidget(self.due_all_btn)
        d_col.addLayout(d_head)
        self.decks_box = QVBoxLayout()
        self.decks_box.setSpacing(8)
        d_col.addLayout(self.decks_box)
        d_col.addStretch(1)
        self._browser_split.addWidget(decks_panel, 5)

        # Right column: Solver bar + Inline Maker + Search + Cards List (stretch 7)
        right_panel = role(QFrame(), 'panel')
        right_panel.setMinimumWidth(0)
        r_col = QVBoxLayout(right_panel)
        r_col.setContentsMargins(14, 12, 14, 12)
        r_col.setSpacing(10)

        self.deck_title_lbl = _wlabel('All flashcards', 'section')
        self.deck_sub_lbl = _wlabel('Select a deck on the left, or start solving immediately.', 'muted')
        r_col.addWidget(self.deck_title_lbl)
        r_col.addWidget(self.deck_sub_lbl)

        # 4 Solve Mode Buttons
        solve_row = QHBoxLayout()
        solve_row.setSpacing(6)
        self.btn_flip = role(QPushButton('▶ Flip (FSRS)'), 'primary')
        self.btn_type = role(QPushButton('⌨ Type'), 'chip')
        self.btn_quiz = role(QPushButton('☑ Quiz'), 'chip')
        self.btn_cram = role(QPushButton('⚡ Cram'), 'chip')
        self.btn_weak = role(QPushButton('Weak cards'), 'pillWarn')
        for b in (self.btn_flip, self.btn_type, self.btn_quiz, self.btn_cram, self.btn_weak):
            b.setCursor(Qt.PointingHandCursor)
            solve_row.addWidget(b)
        solve_row.addStretch(1)
        self.btn_flip.clicked.connect(lambda: self.start_study(self._selected_deck_id, mode='due', study_mode='flip'))
        self.btn_type.clicked.connect(lambda: self.start_study(self._selected_deck_id, mode='due', study_mode='type'))
        self.btn_quiz.clicked.connect(lambda: self.start_study(self._selected_deck_id, mode='cram', study_mode='quiz'))
        self.btn_cram.clicked.connect(lambda: self.start_study(self._selected_deck_id, mode='cram', study_mode='flip'))
        self.btn_weak.clicked.connect(lambda: self.start_study(self._selected_deck_id, mode='weak', study_mode='flip'))
        r_col.addLayout(solve_row)

        # Inline Quick Card Maker
        composer = role(QFrame(), 'insetCard')
        composer.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        c_col = QVBoxLayout(composer)
        c_col.setContentsMargins(12, 10, 12, 10)
        c_col.setSpacing(8)
        c_head = QHBoxLayout()
        c_head.addWidget(label('QUICK CARD MAKER', 'eyebrow'), 1)
        self.quick_deck_combo = QComboBox()
        self.quick_deck_combo.setMinimumWidth(90)
        self.quick_deck_combo.setMinimumContentsLength(10)
        self.quick_deck_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.quick_deck_combo.setToolTip('Target custom deck for new cards')
        c_head.addWidget(self.quick_deck_combo)
        self.quick_cloze_btn = role(QPushButton('{{ Cloze }}'), 'chip')
        self.quick_cloze_btn.setToolTip('Wrap selected text in Front as {{c1::...}}')
        c_head.addWidget(self.quick_cloze_btn)
        c_col.addLayout(c_head)

        self.quick_front = QPlainTextEdit()
        self.quick_front.setPlaceholderText('Front / Question (use {{c1::cloze}} to mask answer)')
        self.quick_front.setFixedHeight(58)
        c_col.addWidget(self.quick_front)
        self.quick_cloze_btn.clicked.connect(lambda: _wrap_cloze_selection(self.quick_front))

        self.quick_back = QPlainTextEdit()
        self.quick_back.setPlaceholderText('Back / Answer (auto-filled when using {{c1::cloze}}, or write full answer)')
        self.quick_back.setFixedHeight(52)
        c_col.addWidget(self.quick_back)

        c_foot = QHBoxLayout()
        c_foot.setSpacing(6)
        self.quick_hint = QLineEdit()
        self.quick_hint.setMinimumHeight(34)
        self.quick_hint.setPlaceholderText('Hint (optional)')
        self.quick_tags = QLineEdit()
        self.quick_tags.setMinimumHeight(34)
        self.quick_tags.setPlaceholderText('Tags')
        self.quick_save_btn = role(QPushButton('Add card'), 'pillAccent')
        self.quick_save_btn.setMinimumHeight(34)
        self.quick_save_btn.setCursor(Qt.PointingHandCursor)
        self.quick_save_btn.clicked.connect(self._quick_save_card)
        c_foot.addWidget(self.quick_hint, 1)
        c_foot.addWidget(self.quick_tags, 1)
        c_foot.addWidget(self.quick_save_btn)
        c_col.addLayout(c_foot)
        r_col.addWidget(composer)

        # Card Search + List
        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText('Filter cards by question, answer, or tag…')
        self.search_input.textChanged.connect(self._render_card_list)
        search_row.addWidget(self.search_input, 1)
        r_col.addLayout(search_row)

        self.cards_box = QVBoxLayout()
        self.cards_box.setSpacing(7)
        r_col.addLayout(self.cards_box)
        r_col.addStretch(1)
        self._browser_split.addWidget(right_panel, 7)

        self.mode_stack.addWidget(browser)

    def _build_arena_view(self):
        arena = role(QFrame(), 'panel')
        col = QVBoxLayout(arena)
        col.setContentsMargins(16, 14, 16, 14)
        col.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.back_btn = role(QPushButton('← Back to decks'), 'quiet')
        self.back_btn.clicked.connect(self._exit_arena)
        top.addWidget(self.back_btn)

        self.arena_title = label('Studying', 'section')
        top.addWidget(self.arena_title, 1)

        self.arena_mode_pill = role(QLabel('FSRS Flip'), 'pillAccent')
        top.addWidget(self.arena_mode_pill)

        self.arena_counter = label('1 / 1', 'muted')
        self.arena_counter.setFont(QFont(MONO_FONT, 10, QFont.Bold))
        top.addWidget(self.arena_counter)

        self.undo_btn = role(QPushButton('Undo'), 'quiet')
        self.undo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(self._undo_last)
        top.addWidget(self.undo_btn)
        col.addLayout(top)

        self.arena_progress = role(QProgressBar(), 'routineProgress')
        self.arena_progress.setRange(0, 100)
        self.arena_progress.setValue(0)
        self.arena_progress.setTextVisible(False)
        self.arena_progress.setFixedHeight(6)
        col.addWidget(self.arena_progress)

        self.arena_stack = QStackedWidget()
        col.addWidget(self.arena_stack, 1)

        # Page 0: Flip / Cram
        flip_page = QWidget()
        f_col = QVBoxLayout(flip_page)
        f_col.setContentsMargins(0, 4, 0, 4)
        f_col.setSpacing(12)

        self.flip_stage = GlassInteractiveFrame(radius=18.0)
        role(self.flip_stage, 'flashcardStage')
        self.flip_stage.setMinimumHeight(195)
        self.flip_stage.setMaximumHeight(250)
        self.flip_stage.setCursor(Qt.PointingHandCursor)
        self.flip_stage.clicked.connect(self._flip_card)
        fs = QVBoxLayout(self.flip_stage)
        fs.setContentsMargins(20, 16, 20, 18)
        fs.setSpacing(10)

        fs_top = QHBoxLayout()
        self.flip_side_pill = role(QLabel('Question'), 'pillAccent')
        fs_top.addWidget(self.flip_side_pill)
        self.flip_meta_lbl = label('', 'muted')
        fs_top.addWidget(self.flip_meta_lbl, 1)
        self.flip_hint_btn = role(QPushButton('Show hint (H)'), 'quiet')
        self.flip_hint_btn.clicked.connect(self._toggle_flip_hint)
        fs_top.addWidget(self.flip_hint_btn)
        fs.addLayout(fs_top)

        self.flip_hint_box = role(QLabel(''), 'pillWarn')
        self.flip_hint_box.setWordWrap(True)
        self.flip_hint_box.hide()
        fs.addWidget(self.flip_hint_box)

        fs.addStretch(1)
        self.flip_text_lbl = role(QLabel(''), 'flashcardText')
        self.flip_text_lbl.setWordWrap(True)
        self.flip_text_lbl.setAlignment(Qt.AlignCenter)
        self.flip_text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        fs.addWidget(self.flip_text_lbl)
        fs.addStretch(1)
        f_col.addWidget(self.flip_stage)

        self.reveal_btn = role(QPushButton('Show Answer (Space)'), 'primary')
        self.reveal_btn.setFixedHeight(40)
        self.reveal_btn.setCursor(Qt.PointingHandCursor)
        self.reveal_btn.clicked.connect(self._reveal_flip_answer)
        f_col.addWidget(self.reveal_btn)

        self.fsrs_row = QWidget()
        fr_layout = QHBoxLayout(self.fsrs_row)
        fr_layout.setContentsMargins(0, 0, 0, 0)
        fr_layout.setSpacing(8)
        self.fsrs_buttons = {}
        for rating, title, r_name in (
            (1, '1 · Again', 'pillDanger'),
            (2, '2 · Hard', 'pillWarn'),
            (3, '3 · Good', 'primary'),
            (4, '4 · Easy', 'pillAccent'),
        ):
            btn = role(QPushButton(title), r_name)
            btn.setMinimumHeight(42)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, r=rating: self._rate_and_advance(r))
            self.fsrs_buttons[rating] = btn
            fr_layout.addWidget(btn, 1)
        self.fsrs_row.hide()
        f_col.addWidget(self.fsrs_row)

        self.cram_row = QWidget()
        cr_layout = QHBoxLayout(self.cram_row)
        cr_layout.setContentsMargins(0, 0, 0, 0)
        cr_layout.setSpacing(8)
        self.cram_miss_btn = role(QPushButton('1 · Still learning (re-queue)'), 'pillWarn')
        self.cram_miss_btn.setMinimumHeight(40)
        self.cram_miss_btn.clicked.connect(lambda: self._cram_step(False))
        self.cram_pass_btn = role(QPushButton('3 · Got it ✓'), 'pillSuccess')
        self.cram_pass_btn.setMinimumHeight(40)
        self.cram_pass_btn.clicked.connect(lambda: self._cram_step(True))
        cr_layout.addWidget(self.cram_miss_btn, 1)
        cr_layout.addWidget(self.cram_pass_btn, 1)
        self.cram_row.hide()
        f_col.addWidget(self.cram_row)
        f_col.addStretch(1)

        self.arena_stack.addWidget(flip_page)

        # Page 1: Type-Answer Active Recall
        type_page = QWidget()
        t_col = QVBoxLayout(type_page)
        t_col.setContentsMargins(0, 4, 0, 4)
        t_col.setSpacing(10)

        type_stage = role(QFrame(), 'flashcardStage')
        type_stage.setMinimumHeight(160)
        ts = QVBoxLayout(type_stage)
        ts.setContentsMargins(18, 14, 18, 14)
        ts.setSpacing(8)
        ts_top = QHBoxLayout()
        ts_top.addWidget(role(QLabel('Type-Answer Recall'), 'pillAccent'))
        self.type_meta_lbl = label('', 'muted')
        ts_top.addWidget(self.type_meta_lbl, 1)
        ts.addLayout(ts_top)
        ts.addStretch(1)
        self.type_prompt_lbl = role(QLabel(''), 'flashcardText')
        self.type_prompt_lbl.setWordWrap(True)
        self.type_prompt_lbl.setAlignment(Qt.AlignCenter)
        ts.addWidget(self.type_prompt_lbl)
        ts.addStretch(1)
        t_col.addWidget(type_stage)

        in_row = QHBoxLayout()
        in_row.setSpacing(8)
        self.type_input = QLineEdit()
        self.type_input.setPlaceholderText('Type your answer and press Enter…')
        self.type_input.setFixedHeight(40)
        self.type_input.returnPressed.connect(self._on_type_enter)
        self.type_check_btn = role(QPushButton('Check Answer'), 'primary')
        self.type_check_btn.setFixedHeight(40)
        self.type_check_btn.clicked.connect(self._check_typed)
        in_row.addWidget(self.type_input, 1)
        in_row.addWidget(self.type_check_btn)
        t_col.addLayout(in_row)

        self.type_feedback_box = role(QFrame(), 'insetCard')
        tf = QVBoxLayout(self.type_feedback_box)
        tf.setContentsMargins(12, 10, 12, 10)
        tf.setSpacing(6)
        self.type_verdict_lbl = role(QLabel('Exact match'), 'pillSuccess')
        tf.addWidget(self.type_verdict_lbl, 0, Qt.AlignLeft)
        self.type_expected_lbl = label('', 'section')
        self.type_expected_lbl.setWordWrap(True)
        self.type_expected_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        tf.addWidget(self.type_expected_lbl)
        tf_btns = QHBoxLayout()
        self.type_rate_buttons = {}
        for rating, text, r_name in (
            (1, 'Again', 'pillDanger'),
            (2, 'Hard', 'pillWarn'),
            (3, 'Good', 'chip'),
            (4, 'Easy', 'pillAccent'),
        ):
            rb = role(QPushButton(text), r_name)
            rb.clicked.connect(lambda _=False, r=rating: self._rate_and_advance(r))
            self.type_rate_buttons[rating] = rb
            tf_btns.addWidget(rb)
        self.type_next_btn = role(QPushButton('Accept && Next →'), 'primary')
        self.type_next_btn.clicked.connect(lambda: self._rate_and_advance(self._type_suggested_rating))
        tf_btns.addStretch(1)
        tf_btns.addWidget(self.type_next_btn)
        tf.addLayout(tf_btns)
        self.type_feedback_box.hide()
        t_col.addWidget(self.type_feedback_box)
        t_col.addStretch(1)
        self.arena_stack.addWidget(type_page)

        # Page 2: Multiple-Choice Quiz
        quiz_page = QWidget()
        q_col = QVBoxLayout(quiz_page)
        q_col.setContentsMargins(0, 4, 0, 4)
        q_col.setSpacing(10)

        quiz_stage = role(QFrame(), 'flashcardStage')
        quiz_stage.setMinimumHeight(140)
        qs = QVBoxLayout(quiz_stage)
        qs.setContentsMargins(18, 14, 18, 14)
        qs.setSpacing(6)
        qs_top = QHBoxLayout()
        qs_top.addWidget(role(QLabel('Quick Quiz'), 'pillAccent'))
        self.quiz_score_lbl = label('Score: 0 / 0', 'muted')
        qs_top.addWidget(self.quiz_score_lbl, 1, Qt.AlignRight)
        qs.addLayout(qs_top)
        qs.addStretch(1)
        self.quiz_prompt_lbl = role(QLabel(''), 'flashcardText')
        self.quiz_prompt_lbl.setWordWrap(True)
        self.quiz_prompt_lbl.setAlignment(Qt.AlignCenter)
        qs.addWidget(self.quiz_prompt_lbl)
        qs.addStretch(1)
        q_col.addWidget(quiz_stage)

        self.quiz_options_box = QVBoxLayout()
        self.quiz_options_box.setSpacing(7)
        q_col.addLayout(self.quiz_options_box)
        self.quiz_option_buttons = []

        self.quiz_next_row = QHBoxLayout()
        self.quiz_feedback_lbl = label('', 'muted')
        self.quiz_next_btn = role(QPushButton('Next question →'), 'primary')
        self.quiz_next_btn.clicked.connect(self._advance_quiz)
        self.quiz_next_btn.hide()
        self.quiz_next_row.addWidget(self.quiz_feedback_lbl, 1)
        self.quiz_next_row.addWidget(self.quiz_next_btn)
        q_col.addLayout(self.quiz_next_row)
        q_col.addStretch(1)
        self.arena_stack.addWidget(quiz_page)

        # Page 3: Session Complete
        done_page = QWidget()
        dn = QVBoxLayout(done_page)
        dn.setContentsMargins(0, 20, 0, 20)
        dn.addStretch(1)
        done_card = role(QFrame(), 'flashcardStage')
        dc = QVBoxLayout(done_card)
        dc.setContentsMargins(24, 22, 24, 22)
        dc.setSpacing(10)
        dc.setAlignment(Qt.AlignCenter)
        dc.addWidget(role(QLabel('Session Complete'), 'pillSuccess'), 0, Qt.AlignCenter)
        self.done_heading = label('Great focus!', 'title')
        self.done_heading.setAlignment(Qt.AlignCenter)
        self.done_stats_lbl = label('', 'muted')
        self.done_stats_lbl.setAlignment(Qt.AlignCenter)
        dc.addWidget(self.done_heading)
        dc.addWidget(self.done_stats_lbl)
        dn_btns = QHBoxLayout()
        dn_btns.setSpacing(8)
        self.done_missed_btn = role(QPushButton('Retry missed'), 'pillWarn')
        self.done_missed_btn.clicked.connect(self._retry_missed)
        self.done_cram_btn = role(QPushButton('Cram again'), 'chip')
        self.done_cram_btn.clicked.connect(lambda: self.start_study(self._selected_deck_id, mode='cram', study_mode=self._study_mode))
        self.done_back_btn = role(QPushButton('Back to decks'), 'primary')
        self.done_back_btn.clicked.connect(self._exit_arena)
        for b in (self.done_missed_btn, self.done_cram_btn, self.done_back_btn):
            dn_btns.addWidget(b)
        dc.addLayout(dn_btns)
        dn.addWidget(done_card)
        dn.addStretch(1)
        self.arena_stack.addWidget(done_page)

        self.mode_stack.addWidget(arena)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = event.size().width()
        h_dir = QBoxLayout.TopToBottom if w < 780 else QBoxLayout.LeftToRight
        if hasattr(self, '_head_box') and self._head_box.direction() != h_dir:
            self._head_box.setDirection(h_dir)
        direction = QBoxLayout.TopToBottom if w < 840 else QBoxLayout.LeftToRight
        if hasattr(self, '_browser_split') and self._browser_split.direction() != direction:
            self._browser_split.setDirection(direction)

    # ── Reload & Browser Rendering ───────────────────────────

    def reload(self, select_deck_id=None):
        if select_deck_id is not None:
            self._selected_deck_id = select_deck_id
        decks = self.store.decks()
        all_cards = self.store.cards()
        stats = self.store.review_stats()
        heat = compute_activity_heatmap(self.root)
        streak = max(stats['streak_days'], heat['current_streak'])

        total_due = sum(1 for c in all_cards if c['is_due'])
        total_cards = len(all_cards)
        total_mastered = sum(1 for c in all_cards if c['is_mastered'])
        self.kpi_due.setText(str(total_due))
        self.kpi_total.setText(str(total_cards))
        self.kpi_mastered.setText(str(total_mastered))
        self.kpi_streak.setText(f'{streak} day' + ('' if streak == 1 else 's'))

        self.due_all_btn.setText(f'Study all due ({total_due}) ▶')
        self.due_all_btn.setEnabled(total_due > 0)

        # Populate quick deck target selector
        custom_decks = [d for d in decks if d['source'] == 'custom']
        prev_quick = self.quick_deck_combo.currentData()
        self.quick_deck_combo.blockSignals(True)
        self.quick_deck_combo.clear()
        for d in custom_decks:
            self.quick_deck_combo.addItem(d['name'], d['id'])
        if not custom_decks:
            self.quick_deck_combo.addItem('General (auto-create)', '__auto__')
        if self._selected_deck_id and not str(self._selected_deck_id).startswith('lecture:'):
            idx = self.quick_deck_combo.findData(self._selected_deck_id)
            if idx >= 0:
                self.quick_deck_combo.setCurrentIndex(idx)
        elif prev_quick:
            idx = self.quick_deck_combo.findData(prev_quick)
            if idx >= 0:
                self.quick_deck_combo.setCurrentIndex(idx)
        self.quick_deck_combo.blockSignals(False)

        self._render_decks(decks, total_due, total_cards)
        self._render_card_list(decks=decks)

    def _render_decks(self, decks, total_due, total_cards):
        _clear_layout(self.decks_box)

        # Smart "All Cards" item
        all_frame = GlassInteractiveFrame(radius=14.0)
        role(all_frame, 'routineCard')
        all_frame.setProperty('selected', self._selected_deck_id is None)
        _restyle(all_frame)
        all_frame.clicked.connect(lambda: self._select_deck(None))
        al = QHBoxLayout(all_frame)
        al.setContentsMargins(12, 10, 12, 10)
        al.setSpacing(8)
        info = QVBoxLayout()
        info.setSpacing(2)
        info.addWidget(_wlabel('All Decks · Combined', 'section'))
        info.addWidget(_wlabel(f'{total_cards} cards · {total_due} due now', 'muted'))
        al.addLayout(info, 1)
        if total_due:
            al.addWidget(role(QLabel(f'{total_due} due'), 'pillAccent'))
        self.decks_box.addWidget(all_frame)

        if not decks:
            empty = role(QFrame(), 'insetCard')
            ec = QVBoxLayout(empty)
            ec.setContentsMargins(12, 12, 12, 12)
            ec.addWidget(_wlabel('No decks yet', 'section'))
            ec.addWidget(_wlabel('Click "+ New deck" or add a card on the right to start.', 'muted'))
            self.decks_box.addWidget(empty)
            return

        for d in decks:
            card = GlassInteractiveFrame(radius=14.0)
            role(card, 'routineCardDone' if d['total'] > 0 and d['due'] == 0 else 'routineCard')
            card.setProperty('selected', self._selected_deck_id == d['id'])
            _restyle(card)
            did = d['id']
            card.clicked.connect(lambda d_id=did: self._select_deck(d_id))

            col = QVBoxLayout(card)
            col.setContentsMargins(12, 10, 12, 10)
            col.setSpacing(6)

            top = QHBoxLayout()
            top.setSpacing(6)
            if d['course']:
                top.addWidget(role(QLabel(d['course'][:18]), 'courseBadge'))
            src_pill = role(QLabel('Lecture' if d['source'] == 'lecture' else 'Custom'), 'pillMuted')
            top.addWidget(src_pill)
            top.addStretch(1)
            if d['due'] > 0:
                top.addWidget(role(QLabel(f"{d['due']} due"), 'pillAccent'))
            elif d['total'] > 0:
                top.addWidget(role(QLabel('Caught up ✓'), 'pillSuccess'))
            col.addLayout(top)

            col.addWidget(_wlabel(d['name'], 'section'))
            meta_row = QHBoxLayout()
            meta_row.setSpacing(6)
            meta_row.addWidget(_wlabel(f"{d['total']} cards · {d['mastered']} mastered · {d['mastery_pct']}%", 'muted'), 1)
            if d['source'] == 'custom':
                edit_b = role(QPushButton('Edit'), 'quiet')
                edit_b.setFixedHeight(28)
                edit_b.setStyleSheet('padding: 2px 8px;')
                edit_b.clicked.connect(lambda _=False, dk=d: self._edit_deck(dk))
                del_b = role(QPushButton('Delete'), 'quiet')
                del_b.setFixedHeight(28)
                del_b.setStyleSheet('padding: 2px 8px;')
                del_b.clicked.connect(lambda _=False, dk=d: self._delete_deck(dk))
                meta_row.addWidget(edit_b)
                meta_row.addWidget(del_b)
            elif d.get('lecture_path'):
                open_b = role(QPushButton('Open lecture'), 'quiet')
                open_b.setFixedHeight(28)
                open_b.setStyleSheet('padding: 2px 8px;')
                open_b.clicked.connect(lambda _=False, p=d['lecture_path']: self.open_lecture_requested.emit(p))
                meta_row.addWidget(open_b)
            col.addLayout(meta_row)

            bar = role(QProgressBar(), 'routineProgress')
            bar.setProperty('met', d['mastery_pct'] >= 80)
            bar.setRange(0, 100)
            bar.setValue(d['mastery_pct'])
            bar.setTextVisible(False)
            bar.setFixedHeight(5)
            col.addWidget(bar)
            self.decks_box.addWidget(card)

    def _select_deck(self, deck_id):
        self._selected_deck_id = deck_id
        self.reload()

    def _render_card_list(self, _text=None, decks=None):
        _clear_layout(self.cards_box)
        decks = decks if decks is not None else self.store.decks()
        selected_deck = next((d for d in decks if d['id'] == self._selected_deck_id), None)
        if selected_deck:
            self.deck_title_lbl.setText(selected_deck['name'])
            src_note = 'Synced from lecture TSV' if selected_deck['source'] == 'lecture' else 'Custom study deck'
            self.deck_sub_lbl.setText(
                f"{selected_deck['total']} cards · {selected_deck['due']} due · {selected_deck['mastery_pct']}% mastered · {src_note}"
            )
        else:
            self._selected_deck_id = None
            self.deck_title_lbl.setText('All flashcards')
            self.deck_sub_lbl.setText('Browse, search, or launch any study mode across all decks.')

        cards = self.store.cards(deck_id=self._selected_deck_id)
        query = self.search_input.text().strip().casefold() if hasattr(self, 'search_input') else ''
        if query:
            cards = [
                c for c in cards
                if query in c['front'].casefold() or query in c['back'].casefold() or query in c.get('tags', '').casefold()
            ]

        has_cards = len(cards) > 0
        has_due = any(c['is_due'] for c in cards)
        has_weak = any(c['is_leech'] or c['lapses'] >= 1 or c['last_rating'] in (1, 2) for c in cards)
        self.btn_flip.setEnabled(has_due)
        self.btn_type.setEnabled(has_cards)
        self.btn_quiz.setEnabled(has_cards)
        self.btn_cram.setEnabled(has_cards)
        self.btn_weak.setVisible(has_weak)

        if not cards:
            empty = role(QFrame(), 'insetCard')
            ec = QVBoxLayout(empty)
            ec.setContentsMargins(14, 14, 14, 14)
            ec.addWidget(_wlabel('No matching cards', 'section'))
            ec.addWidget(_wlabel('Use the Quick Card Maker above or Import TSV to add flashcards.', 'muted'))
            self.cards_box.addWidget(empty)
            return

        for card in cards[:80]:
            row = role(QFrame(), 'insetCard')
            row.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12, 9, 12, 9)
            rl.setSpacing(10)

            copy = QVBoxLayout()
            copy.setSpacing(3)
            badges = QHBoxLayout()
            badges.setSpacing(5)
            badges.addWidget(role(QLabel('CLOZE' if card['kind'] == 'cloze' else 'BASIC'), 'pillAccent'))
            if card['is_leech']:
                badges.addWidget(role(QLabel('Leech'), 'pillDanger'))
            elif card['is_mastered']:
                badges.addWidget(role(QLabel('Mastered'), 'pillSuccess'))
            elif card['is_due']:
                badges.addWidget(role(QLabel('Due'), 'pillWarn'))
            else:
                badges.addWidget(role(QLabel('Scheduled'), 'pillMuted'))
            if card['tags']:
                badges.addWidget(label(f"#{card['tags']}", 'muted'))
            if not self._selected_deck_id:
                badges.addWidget(label(f"· {card['deck_name']}", 'muted'))
            badges.addStretch(1)
            copy.addLayout(badges)

            q_preview = render_cloze_front(card['front']) if card['kind'] == 'cloze' else card['front']
            q_lbl = _wlabel(q_preview.replace('\n', ' '), 'section')
            copy.addWidget(q_lbl)
            a_lbl = _wlabel(card['back'].replace('\n', ' '), 'muted')
            copy.addWidget(a_lbl)
            rl.addLayout(copy, 1)

            if card['source'] == 'custom':
                edit_btn = role(QPushButton('Edit'), 'quiet')
                edit_btn.setFixedHeight(28)
                edit_btn.setStyleSheet('padding: 2px 8px;')
                edit_btn.clicked.connect(lambda _=False, c=card: self._edit_card(c))
                del_btn = role(QPushButton('Delete'), 'quiet')
                del_btn.setFixedHeight(28)
                del_btn.setStyleSheet('padding: 2px 8px;')
                del_btn.clicked.connect(lambda _=False, cid=card['id']: self._delete_card(cid))
                rl.addWidget(edit_btn)
                rl.addWidget(del_btn)
            self.cards_box.addWidget(row)
        self._sync_layout()

    def _sync_layout(self):
        self.cards_box.invalidate()
        cur = self.mode_stack.currentWidget()
        if cur is not None and cur.layout() is not None:
            cur.layout().activate()
        self.mode_stack.updateGeometry()
        w = max(360, self.mode_stack.width() or self.width())
        target_h = self.mode_stack.heightForWidth(w) if cur is not None else 0
        self.mode_stack.setMinimumHeight(max(0, target_h))
        self.updateGeometry()
        if self.layout() is not None:
            self.layout().activate()

    # ── Deck & Card Creation / Editing ───────────────────────

    def _gpa_courses(self):
        try:
            gpa_db = self.root / 'gpa_tracker.sqlite3'
            if not gpa_db.exists():
                return []
            from annie.gpa_tracker import GpaStore
            return [c['name'] for c in GpaStore(gpa_db).courses()]
        except Exception:
            return []

    def _create_deck(self):
        dlg = DeckDialog(self, courses=self._gpa_courses())
        if dlg.exec_() == QDialog.Accepted:
            try:
                deck = self.store.create_deck(*dlg.values())
            except ValueError as exc:
                QMessageBox.warning(self, 'Flashcard deck', str(exc))
                return
            self._selected_deck_id = deck['id']
            self.reload(select_deck_id=deck['id'])
            self.cards_changed.emit()

    def _edit_deck(self, deck):
        dlg = DeckDialog(self, deck=deck, courses=self._gpa_courses())
        if dlg.exec_() == QDialog.Accepted:
            try:
                self.store.rename_deck(deck['id'], *dlg.values())
            except ValueError as exc:
                QMessageBox.warning(self, 'Flashcard deck', str(exc))
                return
            self.reload()
            self.cards_changed.emit()

    def _delete_deck(self, deck):
        ans = QMessageBox.question(
            self, 'Delete deck',
            f"Delete '{deck['name']}' and all {deck['total']} card(s) inside it?",
        )
        if ans != QMessageBox.Yes:
            return
        self.store.delete_deck(deck['id'])
        if self._selected_deck_id == deck['id']:
            self._selected_deck_id = None
        self.reload()
        self.cards_changed.emit()

    def _ensure_custom_deck(self, preferred_id=None):
        decks = [d for d in self.store.decks() if d['source'] == 'custom']
        if preferred_id and preferred_id != '__auto__' and not str(preferred_id).startswith('lecture:'):
            if any(d['id'] == preferred_id for d in decks):
                return preferred_id
        if decks:
            return decks[0]['id']
        created = self.store.create_deck('General Study Deck', description='Custom cards made in Lecture Studio')
        return created['id']

    def open_new_card_dialog(self, front='', back='', deck_id=None):
        target_deck = self._ensure_custom_deck(deck_id or self._selected_deck_id)
        decks = self.store.decks()
        dlg = CardEditorDialog(self, decks=decks, default_deck_id=target_deck, initial_front=front, initial_back=back)
        if dlg.exec_() == QDialog.Accepted:
            vals = dlg.values()
            try:
                self.store.add_card(**vals)
            except ValueError as exc:
                QMessageBox.warning(self, 'Flashcard', str(exc))
                return False
            self.reload(select_deck_id=vals['deck_id'])
            self.cards_changed.emit()
            return True
        return False

    def _quick_save_card(self):
        front = self.quick_front.toPlainText().strip()
        back = self.quick_back.toPlainText().strip()
        hint = self.quick_hint.text().strip()
        tags = self.quick_tags.text().strip()
        if not front:
            self.quick_front.setFocus()
            return
        deck_id = self._ensure_custom_deck(self.quick_deck_combo.currentData())
        try:
            self.store.add_card(deck_id, front, back, hint=hint, tags=tags)
        except ValueError as exc:
            QMessageBox.warning(self, 'Flashcard', str(exc))
            return
        self.quick_front.clear()
        self.quick_back.clear()
        self.quick_hint.clear()
        self.quick_tags.clear()
        self.reload(select_deck_id=deck_id)
        self.cards_changed.emit()

    def _edit_card(self, card):
        dlg = CardEditorDialog(self, decks=self.store.decks(), card=card)
        if dlg.exec_() == QDialog.Accepted:
            vals = dlg.values()
            try:
                self.store.update_card(card['id'], **vals)
            except ValueError as exc:
                QMessageBox.warning(self, 'Flashcard', str(exc))
                return
            self.reload()
            self.cards_changed.emit()

    def _delete_card(self, card_id):
        try:
            self.store.delete_card(card_id)
        except ValueError:
            return
        self.reload()
        self.cards_changed.emit()

    def _import_tsv(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import Flashcards TSV', '', 'TSV / Text (*.tsv *.txt)')
        if not path:
            return
        try:
            text = Path(path).read_text(encoding='utf-8')
            deck_id = self._ensure_custom_deck(self._selected_deck_id)
            count = self.store.import_tsv(deck_id, text)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Import TSV', str(exc))
            return
        self.reload(select_deck_id=deck_id)
        self.cards_changed.emit()
        QMessageBox.information(self, 'Import TSV', f'Imported {count} flashcard(s).')

    def _export_tsv(self):
        tsv = self.store.export_deck_tsv(self._selected_deck_id)
        if not tsv.strip():
            QMessageBox.information(self, 'Export TSV', 'Select a deck with cards to export.')
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Export Flashcards TSV', 'flashcards.tsv', 'TSV (*.tsv)')
        if path:
            atomic_write(path, tsv.encode('utf-8'))

    # ── Solving Arena ────────────────────────────────────────

    def start_study(self, deck_id=None, mode='due', study_mode='flip'):
        if deck_id is not None:
            self._selected_deck_id = deck_id
        queue = self.store.study_queue(deck_id=self._selected_deck_id, mode=mode, limit=80)
        if not queue and mode == 'due':
            queue = self.store.study_queue(deck_id=self._selected_deck_id, mode='cram', limit=80)
            if queue:
                mode = 'cram'
        if not queue:
            QMessageBox.information(self, 'Flashcards', 'No cards available in this deck yet — add a card first!')
            return

        self._arena_queue = list(queue)
        self._arena_index = 0
        self._arena_mode = mode
        self._study_mode = study_mode
        self._flipped = False
        self._missed = []
        self._undo_stack = []
        self._session_reviewed = 0
        self._session_correct = 0
        self.undo_btn.setEnabled(False)

        mode_names = {
            ('flip', 'due'): 'FSRS Spaced Repetition',
            ('flip', 'weak'): 'Weak Cards Drill',
            ('flip', 'cram'): 'Exam Cram Mode',
            ('type', 'due'): 'Type-Answer Recall',
            ('type', 'cram'): 'Type-Answer Cram',
            ('quiz', 'cram'): 'Multiple-Choice Quiz',
            ('quiz', 'due'): 'Multiple-Choice Quiz',
        }
        decks = self.store.decks()
        deck_name = next((d['name'] for d in decks if d['id'] == self._selected_deck_id), 'All Decks')
        self.arena_title.setText(deck_name)
        self.arena_mode_pill.setText(mode_names.get((study_mode, mode), 'Study Session'))

        self.mode_stack.setCurrentIndex(1)
        self._load_arena_card()
        self._sync_layout()

    def start_course_cram(self, course_name):
        mastery = self.store.course_mastery(course_name)
        deck_ids = mastery.get('deck_ids') or []
        if len(deck_ids) == 1:
            self.start_study(deck_ids[0], mode='cram', study_mode='flip')
            return
        pool = [c for c in self.store.cards() if c['deck_id'] in set(deck_ids)] if deck_ids else []
        if not pool:
            # fallback match by card/course text
            needle = course_name.casefold()
            pool = [c for c in self.store.cards() if needle in (c.get('course', '') + ' ' + c.get('deck_name', '')).casefold()]
        if not pool:
            # Offer creating the course deck immediately
            deck = self.store.get_or_create_deck(f'{course_name} · Exam Prep', course=course_name)
            self.reload(select_deck_id=deck['id'])
            QMessageBox.information(
                self, 'Exam Cram',
                f"Created deck '{deck['name']}'. Add cards for this course to start cramming!",
            )
            return
        self._selected_deck_id = deck_ids[0] if deck_ids else None
        self._arena_queue = sorted(pool, key=lambda c: (0 if c['is_leech'] else 1, 0 if c['is_due'] else 1, c['stability']))
        self._arena_index = 0
        self._arena_mode = 'cram'
        self._study_mode = 'flip'
        self._flipped = False
        self._missed = []
        self._undo_stack = []
        self._session_reviewed = 0
        self._session_correct = 0
        self.undo_btn.setEnabled(False)
        self.arena_title.setText(f'{course_name} · Exam Cram')
        self.arena_mode_pill.setText('Exam Cram Mode')
        self.mode_stack.setCurrentIndex(1)
        self._load_arena_card()
        self._sync_layout()

    def _active_card(self):
        if 0 <= self._arena_index < len(self._arena_queue):
            return self._arena_queue[self._arena_index]
        return None

    def _load_arena_card(self):
        card = self._active_card()
        total = max(1, len(self._arena_queue))
        if card is None:
            self._show_session_complete()
            return

        self.arena_counter.setText(f'{self._arena_index + 1} / {len(self._arena_queue)}')
        animate_progress(self.arena_progress, int(round(100 * self._arena_index / total)))
        self._flipped = False
        self._quiz_answered = False
        self._type_checked = False

        if self._study_mode == 'flip':
            self.arena_stack.setCurrentIndex(0)
            is_c = card['kind'] == 'cloze'
            self.flip_side_pill.setText('CLOZE' if is_c else 'QUESTION')
            role(self.flip_side_pill, 'pillAccent')
            _restyle(self.flip_side_pill)
            meta_parts = [card['deck_name']]
            if card.get('tags'):
                meta_parts.append(f"#{card['tags']}")
            self.flip_meta_lbl.setText(' · '.join(meta_parts))
            prompt = render_cloze_front(card['front']) if is_c else card['front']
            self.flip_text_lbl.setText(prompt)
            hint_txt = card.get('hint', '').strip()
            self.flip_hint_box.hide()
            self.flip_hint_box.setText(f'Hint: {hint_txt}')
            self.flip_hint_btn.setVisible(bool(hint_txt))
            self.reveal_btn.show()
            self.fsrs_row.hide()
            self.cram_row.hide()

        elif self._study_mode == 'type':
            self.arena_stack.setCurrentIndex(1)
            is_c = card['kind'] == 'cloze'
            self.type_prompt_lbl.setText(render_cloze_front(card['front']) if is_c else card['front'])
            self.type_meta_lbl.setText(f"{card['deck_name']}" + (f" · Hint: {card['hint']}" if card.get('hint') else ''))
            self.type_input.clear()
            self.type_input.setEnabled(True)
            self.type_check_btn.setEnabled(True)
            self.type_feedback_box.hide()
            self.type_input.setFocus()

        else:  # 'quiz'
            self.arena_stack.setCurrentIndex(2)
            is_c = card['kind'] == 'cloze'
            self.quiz_prompt_lbl.setText(render_cloze_front(card['front']) if is_c else card['front'])
            self.quiz_score_lbl.setText(f'Score: {self._session_correct} / {self._session_reviewed}')
            self.quiz_feedback_lbl.setText('')
            self.quiz_next_btn.hide()
            _clear_layout(self.quiz_options_box)
            self.quiz_option_buttons = []
            pool = self.store.cards(deck_id=self._selected_deck_id)
            if len(pool) < 4:
                pool = self.store.cards()
            options = self.store.mcq_options(card, pool, count=4)
            expected = self.store.expected_answer(card)
            for idx, opt in enumerate(options, 1):
                btn = role(QPushButton(f'{idx}.  {opt.replace("&", "&&")}'), 'quizOption')
                btn.setCursor(Qt.PointingHandCursor)
                btn.setProperty('optionText', opt)
                btn.clicked.connect(lambda _=False, o=opt, e=expected, b=btn: self._pick_quiz_option(b, o, e))
                self.quiz_options_box.addWidget(btn)
                self.quiz_option_buttons.append(btn)

    def _toggle_flip_hint(self):
        if self.flip_hint_btn.isVisible():
            self.flip_hint_box.setVisible(not self.flip_hint_box.isVisible())

    def _flip_card(self):
        if not self._flipped:
            self._reveal_flip_answer()
            return
        card = self._active_card()
        if not card:
            return
        self._flipped = False
        is_c = card['kind'] == 'cloze'
        self.flip_side_pill.setText('CLOZE' if is_c else 'QUESTION')
        role(self.flip_side_pill, 'pillAccent')
        _restyle(self.flip_side_pill)
        self.flip_text_lbl.setText(render_cloze_front(card['front']) if is_c else card['front'])
        pulse_flip(self.flip_stage)

    def _reveal_flip_answer(self):
        card = self._active_card()
        if not card:
            return
        self._flipped = True
        self.flip_side_pill.setText('ANSWER')
        role(self.flip_side_pill, 'pillSuccess')
        _restyle(self.flip_side_pill)
        if card['kind'] == 'cloze':
            body = render_cloze_back(card['front'])
            if card['back'].strip() and card['back'].strip() != cloze_answer_text(card['front']):
                body += f"\n\n{card['back']}"
        else:
            body = card['back']
        self.flip_text_lbl.setText(body)
        pulse_flip(self.flip_stage)
        self.reveal_btn.hide()

        if self._arena_mode == 'cram':
            self.cram_row.show()
            self.fsrs_row.hide()
        else:
            self.cram_row.hide()
            try:
                previews = self.store.preview_intervals(card['id'])
            except Exception:
                previews = {1: '< 10m', 2: '1d', 3: '3d', 4: '6d'}
            labels = {1: '1 · Again', 2: '2 · Hard', 3: '3 · Good', 4: '4 · Easy'}
            for r, btn in self.fsrs_buttons.items():
                btn.setText(f"{labels[r]}\n{previews.get(r, '')}")
            self.fsrs_row.show()

    def _on_type_enter(self):
        if not self._type_checked:
            self._check_typed()
        else:
            self._rate_and_advance(self._type_suggested_rating)

    def _check_typed(self):
        card = self._active_card()
        if not card or self._type_checked:
            return
        self._type_checked = True
        expected = self.store.expected_answer(card)
        res = self.store.check_typed_answer(expected, self.type_input.text())
        self._type_suggested_rating = res['suggested_rating']
        verdict = res['verdict']
        pct = round(res['similarity'] * 100)
        if verdict == 'exact':
            self.type_verdict_lbl.setText(f'Exact match ✓ ({pct}%)')
            role(self.type_verdict_lbl, 'pillSuccess')
        elif verdict == 'close':
            self.type_verdict_lbl.setText(f'Close ({pct}%) — compare carefully')
            role(self.type_verdict_lbl, 'pillWarn')
        else:
            self.type_verdict_lbl.setText(f'Needs review ({pct}%)')
            role(self.type_verdict_lbl, 'pillDanger')
        _restyle(self.type_verdict_lbl)

        full_ans = render_cloze_back(card['front']) if card['kind'] == 'cloze' else card['back']
        self.type_expected_lbl.setText(f'Expected: {full_ans}')
        self.type_input.setEnabled(False)
        self.type_check_btn.setEnabled(False)
        self.type_feedback_box.show()

    def _pick_quiz_option(self, clicked_btn, picked_text, expected_text):
        card = self._active_card()
        if not card or self._quiz_answered:
            return
        self._quiz_answered = True
        correct = picked_text.strip().casefold() == expected_text.strip().casefold()
        self._session_reviewed += 1
        if correct:
            self._session_correct += 1
            self.quiz_feedback_lbl.setText('Correct ✓')
            snap = self.store.snapshot_card_state(card['id'])
            self.store.rate(card['id'], 3)
            self._undo_stack.append((card['id'], snap, self._arena_index))
        else:
            self._missed.append(card)
            self.quiz_feedback_lbl.setText(f'Answer: {expected_text}')
            snap = self.store.snapshot_card_state(card['id'])
            self.store.rate(card['id'], 1)
            self._undo_stack.append((card['id'], snap, self._arena_index))
        self.undo_btn.setEnabled(True)
        self.cards_changed.emit()

        for btn in self.quiz_option_buttons:
            opt = btn.property('optionText') or ''
            if opt.strip().casefold() == expected_text.strip().casefold():
                btn.setProperty('state', 'correct')
            elif btn is clicked_btn and not correct:
                btn.setProperty('state', 'wrong')
            _restyle(btn)
        self.quiz_score_lbl.setText(f'Score: {self._session_correct} / {self._session_reviewed}')
        self.quiz_next_btn.show()
        self.quiz_next_btn.setFocus()

    def _advance_quiz(self):
        self._arena_index += 1
        self._load_arena_card()

    def _rate_and_advance(self, rating):
        card = self._active_card()
        if not card:
            return
        snap = self.store.snapshot_card_state(card['id'])
        try:
            self.store.rate(card['id'], rating)
        except (ImportError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Flashcard review', f'Could not save review: {exc}')
            return
        self._undo_stack.append((card['id'], snap, self._arena_index))
        self.undo_btn.setEnabled(True)
        self._session_reviewed += 1
        if rating >= 2:
            self._session_correct += 1
        else:
            self._missed.append(card)
        self._arena_index += 1
        self.cards_changed.emit()
        self._load_arena_card()

    def _cram_step(self, passed):
        card = self._active_card()
        if not card:
            return
        self._session_reviewed += 1
        if passed:
            self._session_correct += 1
            snap = self.store.snapshot_card_state(card['id'])
            self.store.rate(card['id'], 3)
            self._undo_stack.append((card['id'], snap, self._arena_index))
            self.undo_btn.setEnabled(True)
            self.cards_changed.emit()
        else:
            self._missed.append(card)
            self._arena_queue.append(card)
        self._arena_index += 1
        self._load_arena_card()

    def _undo_last(self):
        if not self._undo_stack:
            return
        cid, snap, prev_idx = self._undo_stack.pop()
        self.store.restore_card_state(cid, snap)
        self._arena_index = prev_idx
        self._session_reviewed = max(0, self._session_reviewed - 1)
        self._missed = [c for c in self._missed if c['id'] != cid]
        self.undo_btn.setEnabled(bool(self._undo_stack))
        self.cards_changed.emit()
        self._load_arena_card()

    def _show_session_complete(self):
        animate_progress(self.arena_progress, 100)
        acc = round(100 * self._session_correct / self._session_reviewed) if self._session_reviewed else 100
        self.done_heading.setText(f'Solved {self._session_reviewed} card(s)!')
        self.done_stats_lbl.setText(f'Accuracy: {acc}% · Missed this session: {len(self._missed)}')
        self.done_missed_btn.setEnabled(len(self._missed) > 0)
        self.arena_stack.setCurrentIndex(3)

    def _retry_missed(self):
        if not self._missed:
            return
        seen = set()
        unique = []
        for c in self._missed:
            if c['id'] not in seen:
                seen.add(c['id'])
                unique.append(c)
        self._arena_queue = unique
        self._arena_index = 0
        self._missed = []
        self._load_arena_card()

    def _exit_arena(self):
        self.mode_stack.setCurrentIndex(0)
        self.reload()
        self._sync_layout()

    def keyPressEvent(self, event):
        if self.mode_stack.currentIndex() != 1:
            super().keyPressEvent(event)
            return
        key = event.key()
        if event.modifiers() & Qt.ControlModifier and key == Qt.Key_Z:
            self._undo_last()
            return
        if key == Qt.Key_Escape:
            self._exit_arena()
            return
        # Never hijack keys when typing in the Type-Answer input
        if self._study_mode == 'type' and self.type_input.hasFocus() and self.type_input.isEnabled():
            super().keyPressEvent(event)
            return
        if self._study_mode == 'flip' and self.arena_stack.currentIndex() == 0:
            if key == Qt.Key_Space:
                if not self._flipped:
                    self._reveal_flip_answer()
                else:
                    self._flip_card()
                return
            if key == Qt.Key_H:
                self._toggle_flip_hint()
                return
            if self._flipped and key in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4):
                rating = key - Qt.Key_0
                if self._arena_mode == 'cram':
                    self._cram_step(rating >= 3)
                else:
                    self._rate_and_advance(rating)
                return
        if self._study_mode == 'quiz' and self.arena_stack.currentIndex() == 2:
            if not self._quiz_answered and key in (Qt.Key_1, Qt.Key_2, Qt.Key_3, Qt.Key_4):
                idx = key - Qt.Key_1
                if 0 <= idx < len(self.quiz_option_buttons):
                    self.quiz_option_buttons[idx].click()
                return
            if self._quiz_answered and key in (Qt.Key_Space, Qt.Key_Return):
                self._advance_quiz()
                return
        super().keyPressEvent(event)
