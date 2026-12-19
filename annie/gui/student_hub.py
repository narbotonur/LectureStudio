"""Exams & Insights Hub: Activity Heatmap, Exam Countdown & Course Readiness, and Mistake Notebook."""
import datetime as dt
from pathlib import Path

from PyQt5.QtCore import QDate, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from annie.flashcard_review import CardReviews
from annie.gui.animations import GlassInteractiveFrame, animate_dialog_in
from annie.gui.design import MONO_FONT, UI_FONT, apply_theme, current_palette, label, role
from annie.student_hub import StudentHubStore, compute_activity_heatmap


def _wlabel(text, kind=''):
    lbl = label(text, kind)
    lbl.setWordWrap(True)
    lbl.setMinimumWidth(0)
    lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
    return lbl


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


def _blend(c0, c1, alpha):
    return QColor(
        int(c0.red() + (c1.red() - c0.red()) * alpha),
        int(c0.green() + (c1.green() - c0.green()) * alpha),
        int(c0.blue() + (c1.blue() - c0.blue()) * alpha),
        int(c0.alpha() + (c1.alpha() - c0.alpha()) * alpha),
    )


class ActivityHeatmapWidget(QWidget):
    """GitHub / Anki-style 16-week Calm Glass heatmap combining focus, reviews, and habits."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._weeks = 16
        self._cells = []
        self._rects = []
        self._hover_idx = -1
        self.setMouseTracking(True)
        self.setMinimumHeight(132)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName('Study and review activity heatmap')

    def set_data(self, heatmap_data):
        self._weeks = max(1, int(heatmap_data.get('weeks', 16)))
        self._cells = list(heatmap_data.get('cells') or [])
        self._hover_idx = -1
        self.update()

    def _level_color(self, level, pal, is_future=False):
        base = QColor(pal['input'])
        if pal['light']:
            base = QColor(15, 23, 42, 16)
        else:
            base.setAlpha(150)
        if is_future:
            f = QColor(base)
            f.setAlpha(max(10, base.alpha() // 3))
            return f
        accent = QColor(pal['accent'])
        strong = QColor(pal['accent_strong'])
        if level <= 0:
            return base
        if level == 1:
            return _blend(base, accent, 0.34)
        if level == 2:
            return _blend(base, accent, 0.58)
        if level == 3:
            return _blend(accent, strong, 0.55)
        c4 = QColor(strong)
        c4.setAlpha(255)
        return c4

    def paintEvent(self, _event):
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        left_pad = 30.0
        top_pad = 18.0
        right_pad = 6.0
        bottom_pad = 4.0

        avail_w = max(80.0, self.width() - left_pad - right_pad)
        avail_h = max(60.0, self.height() - top_pad - bottom_pad)
        weeks = self._weeks
        gap = 4.0 if avail_w > 340 else 2.5
        cell = min((avail_w - gap * (weeks - 1)) / weeks, (avail_h - gap * 6) / 7.0)
        cell = max(6.0, min(22.0, cell))
        step = cell + gap

        grid_w = weeks * step - gap
        start_x = left_pad + max(0.0, (avail_w - grid_w) * 0.5)

        p.setFont(QFont(UI_FONT, 8))
        p.setPen(QColor(pal['muted']))
        lbl_x = max(0.0, start_x - left_pad)
        for row_idx, day_lbl in ((0, 'Mon'), (2, 'Wed'), (4, 'Fri')):
            y = top_pad + row_idx * step
            p.drawText(QRectF(lbl_x, y, left_pad - 6, cell), Qt.AlignVCenter | Qt.AlignRight, day_lbl)

        self._rects = []
        last_month = None
        last_month_x = -100.0
        border_col = QColor(pal['border'])
        hover_col = QColor(pal['text'])
        for idx, cell_data in enumerate(self._cells):
            col = idx // 7
            row = idx % 7
            x = start_x + col * step
            y = top_pad + row * step
            rect = QRectF(x, y, cell, cell)
            self._rects.append((rect, cell_data))

            if row == 0:
                try:
                    d = dt.date.fromisoformat(cell_data['date'])
                    if d.month != last_month and (x - last_month_x) >= 34.0:
                        last_month = d.month
                        last_month_x = x
                        p.setPen(QColor(pal['muted']))
                        p.drawText(QRectF(x, 0, 42, top_pad - 2), Qt.AlignLeft | Qt.AlignVCenter, d.strftime('%b'))
                except ValueError:
                    pass

            fill = self._level_color(cell_data.get('level', 0), pal, cell_data.get('is_future', False))
            p.setBrush(fill)
            if idx == self._hover_idx:
                p.setPen(QPen(hover_col, 1.3))
            else:
                p.setPen(QPen(border_col, 0.7))
            p.drawRoundedRect(rect, 3.2, 3.2)

    def mouseMoveEvent(self, event):
        pos = event.pos()
        found = -1
        for idx, (rect, data) in enumerate(self._rects):
            if rect.contains(pos):
                found = idx
                if data.get('is_future'):
                    tip = f"{data['date']} · Upcoming"
                else:
                    tip = (
                        f"{data['date']}\n"
                        f"Focus: {data.get('minutes', 0)} min · "
                        f"Reviews: {data.get('reviews', 0)} · "
                        f"Routines: {data.get('habits', 0)}"
                    )
                QToolTip.showText(event.globalPos(), tip, self)
                break
        if found != self._hover_idx:
            self._hover_idx = found
            self.update()
        if found == -1:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover_idx != -1:
            self._hover_idx = -1
            self.update()
        super().leaveEvent(event)


class ExamDialog(QDialog):
    """Add or edit a graded exam / quiz for countdown and readiness tracking."""
    def __init__(self, parent=None, exam=None, courses=()):
        super().__init__(parent)
        self.setWindowTitle('Edit exam' if exam else 'Add upcoming exam')
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(8)
        layout.addWidget(label('Edit exam' if exam else 'Add exam countdown', 'title'))

        layout.addWidget(label('Course', 'muted'))
        self.course_combo = QComboBox()
        self.course_combo.setEditable(True)
        for c in courses:
            if c:
                self.course_combo.addItem(c)
        if exam and exam.get('course'):
            self.course_combo.setCurrentText(exam['course'])
        layout.addWidget(self.course_combo)

        layout.addWidget(label('Exam / Quiz title', 'muted'))
        self.title_edit = QLineEdit(exam.get('title', '') if exam else '')
        self.title_edit.setPlaceholderText('e.g., Midterm 2, Final Exam, Quiz 4')
        self.title_edit.setMaxLength(120)
        layout.addWidget(self.title_edit)

        dt_row = QHBoxLayout()
        dt_row.setSpacing(8)
        date_col = QVBoxLayout()
        date_col.addWidget(label('Date', 'muted'))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat('yyyy-MM-dd')
        if exam and exam.get('exam_date'):
            self.date_edit.setDate(QDate.fromString(exam['exam_date'], 'yyyy-MM-dd'))
        else:
            self.date_edit.setDate(QDate.currentDate().addDays(7))
        date_col.addWidget(self.date_edit)
        dt_row.addLayout(date_col, 1)

        time_col = QVBoxLayout()
        time_col.addWidget(label('Time (optional, HH:MM)', 'muted'))
        self.time_edit = QLineEdit(exam.get('exam_time', '') if exam else '')
        self.time_edit.setPlaceholderText('14:00')
        time_col.addWidget(self.time_edit)
        dt_row.addLayout(time_col, 1)
        layout.addLayout(dt_row)

        extra_row = QHBoxLayout()
        extra_row.setSpacing(8)
        loc_col = QVBoxLayout()
        loc_col.addWidget(label('Room / Location', 'muted'))
        self.location_edit = QLineEdit(exam.get('location', '') if exam else '')
        self.location_edit.setPlaceholderText('e.g., 7E.429')
        loc_col.addWidget(self.location_edit)
        extra_row.addLayout(loc_col, 1)

        wt_col = QVBoxLayout()
        wt_col.addWidget(label('GPA Weight %', 'muted'))
        self.weight_spin = QDoubleSpinBox()
        self.weight_spin.setRange(0.0, 100.0)
        self.weight_spin.setDecimals(1)
        self.weight_spin.setSpecialValueText('Auto / unset')
        self.weight_spin.setValue(float(exam['weight_pct']) if exam and exam.get('weight_pct') is not None else 0.0)
        wt_col.addWidget(self.weight_spin)
        extra_row.addLayout(wt_col)
        layout.addLayout(extra_row)

        layout.addWidget(label('Syllabus / Focus notes (optional)', 'muted'))
        self.notes_edit = QLineEdit(exam.get('notes', '') if exam else '')
        self.notes_edit.setPlaceholderText('Chapters 4–7, closed book')
        layout.addWidget(self.notes_edit)

        self.error_lbl = label('', 'muted')
        self.error_lbl.hide()
        layout.addWidget(self.error_lbl)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        apply_theme(self)

    def _accept(self):
        if not self.course_combo.currentText().strip() or not self.title_edit.text().strip():
            self.error_lbl.setText('Enter both a course and an exam title.')
            self.error_lbl.show()
            return
        self.accept()

    def values(self):
        wt = self.weight_spin.value()
        return {
            'course': self.course_combo.currentText().strip(),
            'title': self.title_edit.text().strip(),
            'exam_date': self.date_edit.date().toString('yyyy-MM-dd'),
            'exam_time': self.time_edit.text().strip(),
            'location': self.location_edit.text().strip(),
            'weight_pct': wt if wt > 0 else None,
            'notes': self.notes_edit.text().strip(),
        }

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)


class MistakeDialog(QDialog):
    """Log an error from homework/quizzes to revise and turn into a flashcard."""
    def __init__(self, parent=None, mistake=None, courses=()):
        super().__init__(parent)
        self.setWindowTitle('Edit mistake' if mistake else 'Log study mistake')
        self.setMinimumSize(470, 440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(8)
        layout.addWidget(label('Edit mistake entry' if mistake else 'Log a mistake to fix it permanently', 'title'))

        meta = QHBoxLayout()
        meta.setSpacing(8)
        self.course_combo = QComboBox()
        self.course_combo.setEditable(True)
        self.course_combo.addItem('')
        for c in courses:
            if c:
                self.course_combo.addItem(c)
        if mistake and mistake.get('course'):
            self.course_combo.setCurrentText(mistake['course'])
        self.topic_edit = QLineEdit(mistake.get('topic', '') if mistake else '')
        self.topic_edit.setPlaceholderText('Topic (e.g., Eigenvalues)')
        self.severity_combo = QComboBox()
        for sev, txt in (('high', 'High priority'), ('medium', 'Medium'), ('low', 'Low')):
            self.severity_combo.addItem(txt, sev)
        if mistake and mistake.get('severity'):
            idx = self.severity_combo.findData(mistake['severity'])
            if idx >= 0:
                self.severity_combo.setCurrentIndex(idx)
        else:
            self.severity_combo.setCurrentIndex(1)
        meta.addWidget(self.course_combo, 1)
        meta.addWidget(self.topic_edit, 1)
        meta.addWidget(self.severity_combo)
        layout.addLayout(meta)

        layout.addWidget(label('Problem / Question', 'muted'))
        self.problem_edit = QPlainTextEdit()
        self.problem_edit.setPlainText(mistake.get('problem', '') if mistake else '')
        self.problem_edit.setPlaceholderText('What was the question or proof step?')
        self.problem_edit.setFixedHeight(74)
        layout.addWidget(self.problem_edit)

        layout.addWidget(label('What went wrong', 'muted'))
        self.wrong_edit = QPlainTextEdit()
        self.wrong_edit.setPlainText(mistake.get('what_went_wrong', '') if mistake else '')
        self.wrong_edit.setPlaceholderText('e.g., Forgot to check algebraic vs geometric multiplicity')
        self.wrong_edit.setFixedHeight(64)
        layout.addWidget(self.wrong_edit)

        layout.addWidget(label('Correct approach / Key rule', 'muted'))
        self.fix_edit = QPlainTextEdit()
        self.fix_edit.setPlainText(mistake.get('correct_approach', '') if mistake else '')
        self.fix_edit.setPlaceholderText('Write the exact solution rule so you never repeat the mistake')
        self.fix_edit.setFixedHeight(74)
        layout.addWidget(self.fix_edit)

        self.source_edit = QLineEdit(mistake.get('source', '') if mistake else '')
        self.source_edit.setPlaceholderText('Source (optional, e.g., WeBWorK Set 8 #4)')
        layout.addWidget(self.source_edit)

        self.error_lbl = label('', 'muted')
        self.error_lbl.hide()
        layout.addWidget(self.error_lbl)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        apply_theme(self)

    def _accept(self):
        if not (self.problem_edit.toPlainText().strip()
                and self.wrong_edit.toPlainText().strip()
                and self.fix_edit.toPlainText().strip()):
            self.error_lbl.setText('Fill in the problem, what went wrong, and the correct approach.')
            self.error_lbl.show()
            return
        self.accept()

    def values(self):
        return {
            'course': self.course_combo.currentText().strip(),
            'topic': self.topic_edit.text().strip(),
            'problem': self.problem_edit.toPlainText().strip(),
            'what_went_wrong': self.wrong_edit.toPlainText().strip(),
            'correct_approach': self.fix_edit.toPlainText().strip(),
            'source': self.source_edit.text().strip(),
            'severity': self.severity_combo.currentData() or 'medium',
        }

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)


class StudentHubPage(QWidget):
    """Calm Glass Exams & Insights hub: Activity Heatmap, Exam Readiness, and Mistake Notebook."""

    cram_course_requested = pyqtSignal(str)
    focus_course_requested = pyqtSignal(str)
    drill_weak_cards_requested = pyqtSignal()
    cards_changed = pyqtSignal()

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = Path(root)
        self.store = StudentHubStore(self.root)
        self.card_reviews = CardReviews(self.root)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 2, 6, 12)
        outer.setSpacing(12)

        # Top header
        self._head_box = QBoxLayout(QBoxLayout.LeftToRight)
        self._head_box.setSpacing(8)
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        t_col.addWidget(label('Exams & Insights', 'title'))
        t_col.addWidget(_wlabel('Track exam countdowns, turn mistakes into flashcards, and protect your study streak.', 'muted'))
        self._head_box.addLayout(t_col, 1)

        head_btns = QHBoxLayout()
        head_btns.setSpacing(8)
        self.add_exam_btn = role(QPushButton('+ Add exam'), 'primary')
        self.add_exam_btn.setCursor(Qt.PointingHandCursor)
        self.add_exam_btn.clicked.connect(self.open_add_exam_dialog)
        self.add_mistake_btn = role(QPushButton('+ Log mistake'), 'pillAccent')
        self.add_mistake_btn.setCursor(Qt.PointingHandCursor)
        self.add_mistake_btn.clicked.connect(self.open_add_mistake_dialog)
        head_btns.addWidget(self.add_exam_btn)
        head_btns.addWidget(self.add_mistake_btn)
        head_btns.addStretch(1)
        self._head_box.addLayout(head_btns)
        outer.addLayout(self._head_box)

        # Activity Heatmap & Streak Hero Card
        heat_card = role(QFrame(), 'panel')
        hc = QVBoxLayout(heat_card)
        hc.setContentsMargins(16, 13, 16, 13)
        hc.setSpacing(10)

        self._heat_head = QBoxLayout(QBoxLayout.LeftToRight)
        self._heat_head.setSpacing(8)
        self._heat_head.addWidget(label('Study & Review Activity · Last 20 weeks', 'section'), 1)
        pills_row = QHBoxLayout()
        pills_row.setSpacing(6)
        self.stat_streak = role(QLabel('Streak: 0d'), 'pillSuccess')
        self.stat_week = role(QLabel('This week: 0m · 0 cards'), 'pillAccent')
        self.stat_retention = role(QLabel('Retention: 100%'), 'pillMuted')
        for pill in (self.stat_streak, self.stat_week, self.stat_retention):
            pills_row.addWidget(pill)
        pills_row.addStretch(1)
        self._heat_head.addLayout(pills_row)
        hc.addLayout(self._heat_head)

        self.heatmap = ActivityHeatmapWidget()
        hc.addWidget(self.heatmap)
        outer.addWidget(heat_card)

        # Responsive 2-column split: Exams (left) + Mistake Notebook (right)
        self._split = QBoxLayout(QBoxLayout.LeftToRight)
        self._split.setSpacing(12)

        # Left column: Exam Countdown & Readiness
        exams_panel = role(QFrame(), 'panel')
        exams_panel.setMinimumWidth(0)
        ep = QVBoxLayout(exams_panel)
        ep.setContentsMargins(14, 12, 14, 12)
        ep.setSpacing(8)
        e_head = QHBoxLayout()
        e_head.addWidget(label('Exam Countdown & Readiness', 'section'), 1)
        self.show_done_exams = QCheckBox('Show past')
        self.show_done_exams.toggled.connect(lambda _v: self.reload())
        e_head.addWidget(self.show_done_exams)
        ep.addLayout(e_head)

        self.exams_box = QVBoxLayout()
        self.exams_box.setSpacing(8)
        ep.addLayout(self.exams_box)
        ep.addStretch(1)
        self._split.addWidget(exams_panel, 6)

        # Right column: Mistake Notebook
        mistakes_panel = role(QFrame(), 'panel')
        mistakes_panel.setMinimumWidth(0)
        mp = QVBoxLayout(mistakes_panel)
        mp.setContentsMargins(14, 12, 14, 12)
        mp.setSpacing(8)
        m_head = QHBoxLayout()
        m_head.setSpacing(6)
        m_head.addWidget(label('Mistake Notebook', 'section'), 1)
        self.mistake_course_filter = QComboBox()
        self.mistake_course_filter.setMinimumContentsLength(10)
        self.mistake_course_filter.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.mistake_course_filter.addItem('All courses', '')
        self.mistake_course_filter.currentIndexChanged.connect(lambda _i: self._render_mistakes())
        self.mistake_open_only = QCheckBox('Open only')
        self.mistake_open_only.setChecked(True)
        self.mistake_open_only.toggled.connect(lambda _v: self._render_mistakes())
        m_head.addWidget(self.mistake_course_filter)
        m_head.addWidget(self.mistake_open_only)
        mp.addLayout(m_head)

        # Weak flashcards / Leech alert strip
        self.leech_strip = role(QFrame(), 'warnCallout')
        ls = QHBoxLayout(self.leech_strip)
        ls.setContentsMargins(11, 8, 11, 8)
        self.leech_lbl = label('', 'section')
        self.leech_btn = role(QPushButton('Drill weak cards ▶'), 'pillWarn')
        self.leech_btn.clicked.connect(self.drill_weak_cards_requested.emit)
        ls.addWidget(self.leech_lbl, 1)
        ls.addWidget(self.leech_btn)
        self.leech_strip.hide()
        mp.addWidget(self.leech_strip)

        self.mistakes_box = QVBoxLayout()
        self.mistakes_box.setSpacing(8)
        mp.addLayout(self.mistakes_box)
        mp.addStretch(1)
        self._split.addWidget(mistakes_panel, 6)

        outer.addLayout(self._split, 1)
        self.reload()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = event.size().width()
        h_dir = QBoxLayout.TopToBottom if w < 780 else QBoxLayout.LeftToRight
        if hasattr(self, '_head_box') and self._head_box.direction() != h_dir:
            self._head_box.setDirection(h_dir)
        if hasattr(self, '_heat_head') and self._heat_head.direction() != h_dir:
            self._heat_head.setDirection(h_dir)
        direction = QBoxLayout.TopToBottom if w < 900 else QBoxLayout.LeftToRight
        if hasattr(self, '_split') and self._split.direction() != direction:
            self._split.setDirection(direction)

    def _course_names(self):
        names = set()
        gpa_db = self.root / 'gpa_tracker.sqlite3'
        if gpa_db.exists():
            try:
                from annie.gpa_tracker import GpaStore
                names.update(c['name'] for c in GpaStore(gpa_db).courses())
            except Exception:
                pass
        for e in self.store.list_exams(include_completed=True):
            if e.get('course'):
                names.add(e['course'])
        for m in self.store.list_mistakes():
            if m.get('course'):
                names.add(m['course'])
        return sorted(names)

    def reload(self):
        heat = compute_activity_heatmap(self.root, weeks=20)
        self.heatmap.set_data(heat)
        self.stat_streak.setText(f"Streak: {heat['current_streak']}d · Best {heat['best_streak']}d")
        self.stat_week.setText(f"This week: {heat['week_minutes']}m · {heat['week_reviews']} cards")
        self.stat_retention.setText(f"Retention: {heat['retention_pct']}%")

        prev_filter = self.mistake_course_filter.currentData() or ''
        self.mistake_course_filter.blockSignals(True)
        self.mistake_course_filter.clear()
        self.mistake_course_filter.addItem('All courses', '')
        for cname in self._course_names():
            self.mistake_course_filter.addItem(cname, cname)
        idx = self.mistake_course_filter.findData(prev_filter)
        self.mistake_course_filter.setCurrentIndex(max(0, idx))
        self.mistake_course_filter.blockSignals(False)

        stats = self.card_reviews.review_stats()
        if stats['leech_count'] > 0:
            self.leech_lbl.setText(f"{stats['leech_count']} weak flashcard(s) repeatedly missed (leeches)")
            self.leech_strip.show()
        else:
            self.leech_strip.hide()

        self._render_exams()
        self._render_mistakes()

    def _render_exams(self):
        _clear_layout(self.exams_box)
        include_done = self.show_done_exams.isChecked()
        exams = self.store.list_exams(include_completed=include_done)
        if not exams:
            empty = role(QFrame(), 'insetCard')
            ec = QVBoxLayout(empty)
            ec.setContentsMargins(12, 12, 12, 12)
            ec.addWidget(_wlabel('No exams tracked yet', 'section'))
            ec.addWidget(_wlabel('Add midterms, quizzes, or finals to combine countdowns with card mastery.', 'muted'))
            self.exams_box.addWidget(empty)
            self._sync_layout()
            return

        for exam in exams:
            info = self.store.exam_readiness(exam, card_reviews=self.card_reviews)
            card = GlassInteractiveFrame(radius=14.0)
            urgency = info['urgency']
            tl_role = 'timelineDanger' if urgency == 'critical' and not exam['completed'] else (
                'timelineWarn' if urgency == 'soon' and not exam['completed'] else 'timelineAccent'
            )
            role(card, tl_role)
            col = QVBoxLayout(card)
            col.setContentsMargins(12, 10, 12, 10)
            col.setSpacing(6)

            top = QHBoxLayout()
            top.setSpacing(6)
            top.addWidget(role(QLabel(exam['course'][:20]), 'courseBadge'))
            if exam['completed']:
                top.addWidget(role(QLabel('Completed ✓'), 'pillSuccess'))
            else:
                days = info['days_left']
                d_txt = 'Today!' if days == 0 else ('Tomorrow' if days == 1 else (f'{abs(days)}d ago' if days < 0 else f'In {days}d'))
                p_role = 'pillDanger' if urgency == 'critical' else ('pillWarn' if urgency == 'soon' else 'pillAccent')
                top.addWidget(role(QLabel(d_txt), p_role))
            if info['weight_pct'] is not None:
                top.addWidget(role(QLabel(f"{info['weight_pct']:g}% GPA"), 'pillMuted'))
            top.addStretch(1)
            when_str = exam['exam_date'] + (f" · {exam['exam_time']}" if exam.get('exam_time') else '')
            top.addWidget(label(when_str, 'muted'))
            col.addLayout(top)

            title_row = QHBoxLayout()
            title_row.addWidget(label(exam['title'], 'section'), 1)
            if exam.get('location'):
                title_row.addWidget(label(exam['location'], 'muted'))
            col.addLayout(title_row)

            # Readiness bar & breakdown
            bar_row = QHBoxLayout()
            bar_row.setSpacing(8)
            bar = role(QProgressBar(), 'routineProgress')
            bar.setProperty('met', info['readiness_pct'] >= 75)
            bar.setRange(0, 100)
            bar.setValue(info['readiness_pct'])
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            bar_row.addWidget(bar, 1)
            bar_row.addWidget(label(f"Readiness {info['readiness_pct']}%", 'muted'))
            col.addLayout(bar_row)

            parts = [f"Cards: {info['cards_mastered']}/{info['cards_total']} mastered"]
            if info['open_mistakes']:
                parts.append(f"{info['open_mistakes']} open mistake(s)")
            if info['current_percent'] is not None:
                parts.append(f"Course avg: {info['current_percent']:.1f}% ({info['current_letter']})")
            col.addWidget(_wlabel(' · '.join(parts), 'muted'))

            actions = QHBoxLayout()
            actions.setSpacing(4)
            cram_b = role(QPushButton('⚡ Cram'), 'pillAccent')
            cram_b.setFixedHeight(26)
            cram_b.clicked.connect(lambda _=False, c=exam['course']: self.cram_course_requested.emit(c))
            focus_b = role(QPushButton('▶ Focus'), 'chip')
            focus_b.setFixedHeight(26)
            focus_b.clicked.connect(lambda _=False, c=exam['course']: self.focus_course_requested.emit(c))
            done_b = role(QPushButton('Reopen' if exam['completed'] else 'Done ✓'), 'quiet')
            done_b.setFixedHeight(26)
            done_b.clicked.connect(lambda _=False, eid=exam['id'], cur=bool(exam['completed']): self._toggle_exam_done(eid, not cur))
            edit_b = role(QPushButton('Edit'), 'quiet')
            edit_b.setFixedHeight(26)
            edit_b.clicked.connect(lambda _=False, ex=exam: self._edit_exam(ex))
            del_b = role(QPushButton('Del'), 'quiet')
            del_b.setFixedHeight(26)
            del_b.clicked.connect(lambda _=False, eid=exam['id']: self._delete_exam(eid))
            for b in (cram_b, focus_b, done_b, edit_b, del_b):
                b.setMinimumWidth(0)
                b.setFixedHeight(28)
                b.setStyleSheet('padding: 2px 9px;')
            for b in (cram_b, focus_b):
                actions.addWidget(b)
            actions.addStretch(1)
            for b in (done_b, edit_b, del_b):
                actions.addWidget(b)
            col.addLayout(actions)
            self.exams_box.addWidget(card)
        self._sync_layout()

    def _render_mistakes(self):
        _clear_layout(self.mistakes_box)
        course = self.mistake_course_filter.currentData() or ''
        status = 'open' if self.mistake_open_only.isChecked() else None
        mistakes = self.store.list_mistakes(course=course or None, status=status)
        if not mistakes:
            empty = role(QFrame(), 'insetCard')
            ec = QVBoxLayout(empty)
            ec.setContentsMargins(12, 12, 12, 12)
            ec.addWidget(_wlabel('No logged mistakes here', 'section'))
            ec.addWidget(_wlabel('Log tricky homework or quiz errors and convert them into FSRS flashcards in one click.', 'muted'))
            self.mistakes_box.addWidget(empty)
            self._sync_layout()
            return

        for m in mistakes:
            card = role(QFrame(), 'routineCardDone' if m['status'] == 'resolved' else 'routineCard')
            col = QVBoxLayout(card)
            col.setContentsMargins(12, 10, 12, 10)
            col.setSpacing(6)

            top = QHBoxLayout()
            top.setSpacing(6)
            if m['course']:
                top.addWidget(role(QLabel(m['course'][:18]), 'courseBadge'))
            sev_role = 'pillDanger' if m['severity'] == 'high' else ('pillWarn' if m['severity'] == 'medium' else 'pillMuted')
            top.addWidget(role(QLabel(m['severity'].capitalize()), sev_role))
            if m['topic']:
                top.addWidget(label(m['topic'], 'muted'))
            top.addStretch(1)
            if m['status'] == 'resolved':
                top.addWidget(role(QLabel('Mastered ✓'), 'pillSuccess'))
            col.addLayout(top)

            col.addWidget(_wlabel(m['problem'], 'section'))
            col.addWidget(_wlabel(f"Mistake: {m['what_went_wrong']}", 'muted'))
            col.addWidget(_wlabel(f"Rule / Fix: {m['correct_approach']}", 'muted'))

            actions = QHBoxLayout()
            actions.setSpacing(6)
            if m.get('flashcard_id'):
                fc_btn = role(QPushButton('✓ In Flashcards'), 'pillSuccess')
            else:
                fc_btn = role(QPushButton('→ Make Flashcard'), 'pillAccent')
            fc_btn.setFixedHeight(26)
            fc_btn.clicked.connect(lambda _=False, mid=m['id']: self._convert_mistake_to_card(mid))

            res_btn = role(QPushButton('Reopen' if m['status'] == 'resolved' else 'Mark mastered ✓'), 'quiet')
            res_btn.setFixedHeight(26)
            res_btn.clicked.connect(lambda _=False, mid=m['id'], st=m['status']: self._toggle_mistake_status(mid, 'open' if st == 'resolved' else 'resolved'))

            edit_b = role(QPushButton('Edit'), 'quiet')
            edit_b.setFixedHeight(26)
            edit_b.clicked.connect(lambda _=False, row=m: self._edit_mistake(row))

            del_b = role(QPushButton('Delete'), 'quiet')
            del_b.setFixedHeight(26)
            del_b.clicked.connect(lambda _=False, mid=m['id']: self._delete_mistake(mid))

            for b in (fc_btn, res_btn, edit_b, del_b):
                b.setFixedHeight(28)
                b.setStyleSheet('padding: 2px 9px;')
            actions.addWidget(fc_btn)
            actions.addStretch(1)
            for b in (res_btn, edit_b, del_b):
                actions.addWidget(b)
            col.addLayout(actions)
            self.mistakes_box.addWidget(card)
        self._sync_layout()

    def _sync_layout(self):
        self.updateGeometry()
        if self.layout() is not None:
            self.layout().activate()

    # ── Actions ──────────────────────────────────────────────

    def open_add_exam_dialog(self):
        dlg = ExamDialog(self, courses=self._course_names())
        if dlg.exec_() == QDialog.Accepted:
            try:
                self.store.add_exam(**dlg.values())
            except ValueError as exc:
                QMessageBox.warning(self, 'Exam countdown', str(exc))
                return
            self.reload()

    def _edit_exam(self, exam):
        dlg = ExamDialog(self, exam=exam, courses=self._course_names())
        if dlg.exec_() == QDialog.Accepted:
            try:
                self.store.update_exam(exam['id'], **dlg.values())
            except ValueError as exc:
                QMessageBox.warning(self, 'Exam countdown', str(exc))
                return
            self.reload()

    def _toggle_exam_done(self, exam_id, done):
        self.store.set_exam_completed(exam_id, done)
        self.reload()

    def _delete_exam(self, exam_id):
        self.store.delete_exam(exam_id)
        self.reload()

    def open_add_mistake_dialog(self):
        dlg = MistakeDialog(self, courses=self._course_names())
        if dlg.exec_() == QDialog.Accepted:
            try:
                self.store.add_mistake(**dlg.values())
            except ValueError as exc:
                QMessageBox.warning(self, 'Mistake Notebook', str(exc))
                return
            self.reload()

    def _edit_mistake(self, mistake):
        dlg = MistakeDialog(self, mistake=mistake, courses=self._course_names())
        if dlg.exec_() == QDialog.Accepted:
            try:
                self.store.update_mistake(mistake['id'], **dlg.values())
            except ValueError as exc:
                QMessageBox.warning(self, 'Mistake Notebook', str(exc))
                return
            self.reload()

    def _toggle_mistake_status(self, mistake_id, status):
        self.store.set_mistake_status(mistake_id, status)
        self.reload()

    def _delete_mistake(self, mistake_id):
        self.store.delete_mistake(mistake_id)
        self.reload()

    def _convert_mistake_to_card(self, mistake_id):
        try:
            self.store.convert_to_flashcard(mistake_id, self.card_reviews)
        except ValueError as exc:
            QMessageBox.warning(self, 'Flashcard creation', str(exc))
            return
        self.reload()
        self.cards_changed.emit()
