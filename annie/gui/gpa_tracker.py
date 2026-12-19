"""Course, component-grade and credit-weighted GPA workspace."""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QInputDialog,
                            QDialogButtonBox, QDoubleSpinBox, QFormLayout, QFrame,
                            QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                            QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QSlider, QSplitter,
                            QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from annie.gpa_tracker import GRADE_SCALE, GpaStore
from annie.gui.animations import animate_dialog_in, animate_progress
from annie.gui.design import MONO_FONT, current_palette, label, role


def _metric(title):
    card = role(QFrame(), 'panel')
    box = QVBoxLayout(card)
    box.setContentsMargins(12, 7, 12, 7)
    box.setSpacing(2)
    box.addWidget(label(title, 'muted'))
    value = label('—', 'section')
    box.addWidget(value)
    return card, value


class CourseDialog(QDialog):
    def __init__(self, parent=None, course=None, semester=''):
        super().__init__(parent)
        self.setWindowTitle('Edit course' if course else 'Add course')
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(course['name'] if course else '')
        self.name.setPlaceholderText('MATH 251')
        self.credits = QDoubleSpinBox()
        self.credits.setRange(.5, 30)
        self.credits.setSingleStep(.5)
        self.credits.setDecimals(1)
        self.credits.setValue(course['credits'] if course else 5)
        self.target = QComboBox()
        for letter, minimum, points in GRADE_SCALE[:-1]:
            self.target.addItem(f'{letter} · at least {minimum:g}% · {points:.2f} GPA', minimum)
        target = course['target_percent'] if course else 85
        self.target.setCurrentIndex(max(0, self.target.findData(target)))
        self.semester = QLineEdit(course.get('semester', '') if course else semester)
        self.semester.setPlaceholderText('2026 Fall')
        form.addRow('Course', self.name)
        form.addRow('Semester', self.semester)
        form.addRow('Credits', self.credits)
        form.addRow('Target', self.target)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)

    def values(self):
        return self.name.text(), self.credits.value(), self.target.currentData()

    def semester_name(self):
        return self.semester.text().strip()


class ComponentDialog(QDialog):
    def __init__(self, parent=None, item=None):
        super().__init__(parent)
        self.setWindowTitle('Edit grade component' if item else 'Add grade component')
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(item['name'] if item else '')
        self.name.setPlaceholderText('Midterm 1')
        self.weight = QDoubleSpinBox()
        self.weight.setRange(.01, 100)
        self.weight.setDecimals(2)
        self.weight.setSuffix(' %')
        self.weight.setValue(item['weight'] if item else 10)
        self.graded = QCheckBox('A score has been posted')
        self.graded.setChecked(bool(item and item['score'] is not None))
        self.score = QLineEdit()
        self.score.setPlaceholderText('85% or 17/20')
        self.score.setText((item.get('score_input') or f"{item['score']:g}%")
                           if item and item['score'] is not None else '')
        self.score.setAccessibleName('Posted score as a percent or earned/possible points')
        self.score.setEnabled(self.graded.isChecked())
        self.graded.toggled.connect(self.score.setEnabled)
        form.addRow('Component', self.name)
        form.addRow('Course weight', self.weight)
        form.addRow('', self.graded)
        form.addRow('Your score', self.score)
        layout.addLayout(form)
        note = label('Leave the score unchecked for upcoming work. Weights across a course cannot exceed 100%.')
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)

    def values(self):
        return self.name.text(), self.weight.value(), self.score.text() if self.graded.isChecked() else None


class GpaTrackerPage(QWidget):
    changed = pyqtSignal()
    def __init__(self, parent=None, store=None):
        super().__init__(parent)
        self.store = store or GpaStore()
        self._courses = []
        self._scenario = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(7)
        heading = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(1)
        titles.addWidget(label('Courses & GPA', 'title'))
        subtitle = label('Track assessed work, estimate your semester GPA, and see what your target requires.', 'muted')
        subtitle.setWordWrap(True)
        titles.addWidget(subtitle)
        heading.addLayout(titles, 1)
        self.add_course_button = role(QPushButton('+ Add course'), 'primary')
        self.add_course_button.clicked.connect(self._add_course)
        heading.addWidget(self.add_course_button)
        layout.addLayout(heading)

        filters = QHBoxLayout()
        self.semester = QComboBox()
        self.semester.setAccessibleName('Filter courses by semester')
        self.semester.currentIndexChanged.connect(lambda _: self.reload())
        self.archived = QCheckBox('Include archived')
        self.archived.toggled.connect(lambda _: self.reload())
        filters.addWidget(self.semester, 1)
        filters.addWidget(self.archived)
        layout.addLayout(filters)
        stats = QHBoxLayout()
        self.gpa_card, self.gpa_value = _metric('Estimated semester GPA')
        self.target_card, self.target_value = _metric('Target GPA')
        self.credit_card, self.credit_value = _metric('Tracked credits')
        for card in (self.gpa_card, self.target_card, self.credit_card):
            stats.addWidget(card, 1)
        layout.addLayout(stats)

        split = self.split = QSplitter(Qt.Horizontal)
        courses_panel = self.courses_panel = role(QFrame(), 'panel')
        courses_layout = QVBoxLayout(courses_panel)
        courses_layout.addWidget(label('Courses', 'section'))
        self.course_list = QListWidget()
        self.course_list.setAccessibleName('Tracked courses')
        self.course_list.currentRowChanged.connect(self._course_selected)
        courses_layout.addWidget(self.course_list, 1)
        course_actions = QHBoxLayout()
        self.edit_course_button = QPushButton('Edit')
        self.edit_course_button.clicked.connect(self._edit_course)
        self.delete_course_button = QPushButton('Delete')
        self.delete_course_button.clicked.connect(self._delete_course)
        self.archive_button = QPushButton('Archive')
        self.archive_button.clicked.connect(self._archive_course)
        course_actions.addWidget(self.edit_course_button)
        course_actions.addWidget(self.archive_button)
        course_actions.addWidget(self.delete_course_button)
        courses_layout.addLayout(course_actions)
        split.addWidget(courses_panel)

        detail_panel = role(QFrame(), 'panel')
        detail_layout = QVBoxLayout(detail_panel)
        detail_header = QHBoxLayout()
        detail_header.setSpacing(10)
        detail_titles = QVBoxLayout()
        detail_titles.setSpacing(2)
        self.course_title = label('Choose a course', 'section')
        detail_titles.addWidget(self.course_title)
        self.course_status = label('Add a course to begin.')
        self.course_status.setWordWrap(True)
        detail_titles.addWidget(self.course_status)
        detail_header.addLayout(detail_titles, 1)

        kpi_avg = role(QFrame(), 'kpiSuccessCard')
        kpi_avg_box = QVBoxLayout(kpi_avg)
        kpi_avg_box.setContentsMargins(10, 6, 10, 6)
        kpi_avg_box.setSpacing(1)
        kpi_avg_box.addWidget(label('Graded Avg', 'muted'))
        self.current_value = label('—', 'kpiSuccessVal')
        kpi_avg_box.addWidget(self.current_value)
        detail_header.addWidget(kpi_avg)

        kpi_gpa = role(QFrame(), 'kpiAccentCard')
        kpi_gpa_box = QVBoxLayout(kpi_gpa)
        kpi_gpa_box.setContentsMargins(10, 6, 10, 6)
        kpi_gpa_box.setSpacing(1)
        kpi_gpa_box.addWidget(label('Est. Sem GPA', 'eyebrow'))
        self.gpa_kpi_value = label('—', 'kpiAccentVal')
        kpi_gpa_box.addWidget(self.gpa_kpi_value)
        detail_header.addWidget(kpi_gpa)
        detail_layout.addLayout(detail_header)

        course_stats = QHBoxLayout()
        self.goal_card, self.goal_value = _metric('Target')
        self.need_card, self.need_value = _metric('Needed on remaining work')
        for card in (self.goal_card, self.need_card):
            course_stats.addWidget(card, 1)
        detail_layout.addLayout(course_stats)
        component_header = QHBoxLayout()
        component_header.addWidget(label('Grade components', 'section'), 1)
        self.add_component_button = QPushButton('+ Add component')
        self.add_component_button.clicked.connect(self._add_component)
        self.paste_button = QPushButton('Paste scores')
        self.paste_button.clicked.connect(self._paste_scores)
        self.template_button = QPushButton('Weights…')
        self.template_button.clicked.connect(self._weight_template)
        component_header.addWidget(self.paste_button)
        component_header.addWidget(self.template_button)
        component_header.addWidget(self.add_component_button)
        detail_layout.addLayout(component_header)
        self.table = QTableWidget(0, 4)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(140)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setHorizontalHeaderLabels(['Component', 'Weight', 'Score', 'Contribution'])
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed |
                                   QAbstractItemView.SelectedClicked)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.itemChanged.connect(self._score_changed)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, 4):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        detail_layout.addWidget(self.table, 1)
        hint = label('Edit a score in the table: 85%, 17/20, or leave blank for upcoming work. Enter saves it.')
        hint.setWordWrap(True)
        detail_layout.addWidget(hint)
        what_if_card = role(QFrame(), 'insetCard')
        what_if_col = QVBoxLayout(what_if_card)
        what_if_col.setContentsMargins(12, 10, 12, 10)
        what_if_col.setSpacing(6)
        what_if_top = QHBoxLayout()
        what_if_top.addWidget(label('WHAT-IF SCENARIO (DOES NOT OVERWRITE GRADES)', 'eyebrow'), 1)
        self.what_if_headline = label('Projected final: —', 'section')
        what_if_top.addWidget(self.what_if_headline)
        what_if_col.addLayout(what_if_top)

        what_if = QHBoxLayout()
        what_if.setSpacing(8)
        what_if.addWidget(label('If remaining work =', 'muted'))
        self.what_if_slider = QSlider(Qt.Horizontal)
        self.what_if_slider.setRange(0, 100)
        self.what_if_slider.setValue(80)
        self.what_if_slider.setObjectName('whatIfSlider')
        self.what_if_slider.setAccessibleName('Hypothetical average slider')
        self.what_if_slider.valueChanged.connect(lambda v: self.what_if_score.setValue(float(v)))
        what_if.addWidget(self.what_if_slider, 1)
        self.what_if_score = QDoubleSpinBox()
        self.what_if_score.setRange(0, 100)
        self.what_if_score.setSuffix(' %')
        self.what_if_score.setValue(80)
        self.what_if_score.setAccessibleName('Hypothetical average on all remaining course work')
        self.what_if_score.valueChanged.connect(self._on_what_if_spin)
        what_if.addWidget(self.what_if_score)
        self.component_scenario = QPushButton('By component…')
        self.component_scenario.clicked.connect(self._edit_scenario)
        what_if.addWidget(self.component_scenario)
        what_if_col.addLayout(what_if)
        self.what_if_bar = QProgressBar()
        self.what_if_bar.setRange(0, 100)
        self.what_if_bar.setValue(0)
        self.what_if_bar.setTextVisible(False)
        self.what_if_bar.setFixedHeight(5)
        what_if_col.addWidget(self.what_if_bar)
        self.what_if_result = label('Choose a course to explore a scenario.', 'muted')
        self.what_if_result.setWordWrap(True)
        what_if_col.addWidget(self.what_if_result)
        detail_layout.addWidget(what_if_card)
        component_actions = QHBoxLayout()
        component_actions.addStretch()
        self.edit_component_button = QPushButton('Edit component')
        self.edit_component_button.clicked.connect(self._edit_component)
        self.delete_component_button = QPushButton('Delete component')
        self.delete_component_button.clicked.connect(self._delete_component)
        component_actions.addWidget(self.edit_component_button)
        component_actions.addWidget(self.delete_component_button)
        detail_layout.addLayout(component_actions)
        split.addWidget(detail_panel)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        split.setSizes([260, 760])
        layout.addWidget(split, 1)
        footer = label('Estimates use the NU undergraduate common grading scale. Official grades and GPA come from your instructor and the Registrar.')
        footer.setWordWrap(True)
        layout.addWidget(footer)
        self.reload()

    def set_compact(self, compact):
        orientation = Qt.Vertical if compact else Qt.Horizontal
        if self.split.orientation() == orientation:
            return
        self.courses_panel.setMaximumHeight(166 if compact else 16777215)
        self.split.setOrientation(orientation)
        self.split.setSizes([160, 600] if compact else [260, 760])

    def _selected_course(self):
        row = self.course_list.currentRow()
        return self._courses[row] if 0 <= row < len(self._courses) else None

    def _selected_component(self):
        course = self._selected_course()
        row = self.table.currentRow()
        if course and row >= 0:
            items = self.store.assessments(course['id'])
            return items[row] if row < len(items) else None
        return None

    def reload(self, select_id=None):
        previous = select_id or (self._selected_course() or {}).get('id')
        semester_name = self.semester.currentData()
        self.semester.blockSignals(True)
        self.semester.clear()
        self.semester.addItem('All semesters', None)
        for name in self.store.semesters():
            self.semester.addItem(name or 'Unassigned semester', name)
        self.semester.setCurrentIndex(max(0, self.semester.findData(semester_name)))
        self.semester.blockSignals(False)
        self._courses = self.store.courses(semester_name, include_archived=self.archived.isChecked())
        self.course_list.blockSignals(True)
        self.course_list.clear()
        selected_row = -1
        for row, course in enumerate(self._courses):
            summary = self.store.summary(course['id'])
            current = ('No grades' if summary['current_percent'] is None else
                       f"{summary['current_letter']} · {summary['current_percent']:.1f}%")
            item = QListWidgetItem(f"{course['name']}\n{course['credits']:g} credits · {current}")
            self.course_list.addItem(item)
            if course['id'] == previous:
                selected_row = row
        self.course_list.blockSignals(False)
        semester = self.store.semester_summary(semester_name, include_archived=self.archived.isChecked())
        gpa_txt = '—' if semester['estimated_gpa'] is None else f"{semester['estimated_gpa']:.2f} / 4.00 · {semester['estimated_credits']:g} with grades"
        self.gpa_value.setText(gpa_txt)
        if hasattr(self, 'gpa_kpi_value'):
            self.gpa_kpi_value.setText('—' if semester['estimated_gpa'] is None else f"{semester['estimated_gpa']:.2f} / 4.00")
        self.target_value.setText('—' if semester['target_gpa'] is None else f"{semester['target_gpa']:.2f} / 4.00")
        self.credit_value.setText(f"{semester['credits']:g}")
        if self._courses:
            self.course_list.setCurrentRow(selected_row if selected_row >= 0 else 0)
        else:
            self.course_list.setCurrentRow(-1)
            self._course_selected(-1)

    def _course_selected(self, row):
        course = self._selected_course()
        enabled = course is not None
        if course:
            self.archive_button.setText('Restore' if course.get('archived') else 'Archive')
        for widget in (self.edit_course_button, self.delete_course_button, self.archive_button,
                       self.add_component_button, self.what_if_score, self.what_if_slider,
                       self.component_scenario, self.paste_button, self.template_button):
            widget.setEnabled(enabled)
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        if not course:
            self.course_title.setText('Choose a course')
            self.current_value.setText('—')
            self.goal_value.setText('—')
            self.need_value.setText('—')
            self.course_status.setText('Add a course to begin.')
            self.table.blockSignals(False)
            self._selection_changed()
            self._update_what_if()
            return
        summary = self.store.summary(course['id'])
        self.course_title.setText(f"{course['name']} · {course['credits']:g} credits")
        if summary['current_percent'] is None:
            self.current_value.setText('—')
        else:
            self.current_value.setText(f"{summary['current_letter']} · {summary['current_percent']:.1f}%")
        self.goal_value.setText(f"{summary['target_letter']} · {summary['target_percent']:g}%")
        required = summary['required_percent']
        if required is None:
            self.need_value.setText('Course complete')
        elif required <= 0:
            self.need_value.setText('Target secured')
        elif required > 100:
            self.need_value.setText(f'{required:.1f}% · out of reach')
        else:
            self.need_value.setText(f'{required:.1f}%')
        missing = 100 - summary['total_weight']
        status = (f"Earned {summary['earned_points']:.2f} / 100 course points · "
                  f"{summary['graded_weight']:g}% of the course graded.")
        if missing > .001:
            status += f' Breakdown incomplete: {missing:g}% is not configured; remaining-average estimates include it.'
        if required is not None and required > 100:
            status += ' The selected target cannot be reached with the recorded scores.'
        self.course_status.setText(status)
        for row, item in enumerate(summary['items']):
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(item['name']))
            self.table.setItem(row, 1, QTableWidgetItem(f"{item['weight']:g}%"))
            if item['score'] is None:
                score, contribution = 'Not graded', '—'
            else:
                score = item.get('score_input') or f"{item['score']:g}%"
                contribution = f"{item['weight'] * item['score'] / 100:.2f} / {item['weight']:g}"
            score_item = QTableWidgetItem(score)
            score_item.setData(Qt.UserRole, item['id'])
            score_item.setToolTip('Edit: percentage or earned/possible points. Blank clears a posted grade.')
            self.table.setItem(row, 2, score_item)
            self.table.setItem(row, 3, QTableWidgetItem(contribution))
            for column in (0, 1, 3):
                cell = self.table.item(row, column)
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
            fg = QColor(current_palette()['text'])
            for column in range(4):
                self.table.item(row, column).setForeground(fg)
        self.table.blockSignals(False)
        if summary['items']:
            self.table.selectRow(0)
        self._selection_changed()
        self._update_what_if()

    def _selection_changed(self):
        enabled = self._selected_component() is not None
        self.edit_component_button.setEnabled(enabled)
        self.delete_component_button.setEnabled(enabled)

    def _score_changed(self, item):
        if item.column() != 2 or not item.data(Qt.UserRole):
            return
        course = self._selected_course()
        if not course:
            return
        row = item.row()
        error = None
        try:
            self.store.set_score(item.data(Qt.UserRole), item.text())
            self.changed.emit()
        except ValueError as exc:
            error = str(exc)
        self.reload(course['id'])
        if row < self.table.rowCount():
            self.table.setCurrentCell(row, 2)
        if error:
            self.course_status.setText(error + ' The previous score was kept.')

    def _on_what_if_spin(self, val):
        if hasattr(self, 'what_if_slider'):
            ival = int(round(val))
            if self.what_if_slider.value() != ival:
                self.what_if_slider.blockSignals(True)
                self.what_if_slider.setValue(ival)
                self.what_if_slider.blockSignals(False)
        self._update_what_if()

    def _update_what_if(self, *_):
        course = self._selected_course()
        if not course:
            if hasattr(self, 'what_if_headline'):
                self.what_if_headline.setText('Projected final: —')
            if hasattr(self, 'what_if_bar'):
                animate_progress(self.what_if_bar, 0)
            self.what_if_result.setText('Choose a course to explore a scenario.')
            return
        result = self.store.what_if(course['id'], self.what_if_score.value(), self._active_scenario(course['id']))
        if hasattr(self, 'what_if_headline'):
            self.what_if_headline.setText(f"Projected final: {result['projected_percent']:.1f}%")
        if hasattr(self, 'what_if_bar'):
            animate_progress(self.what_if_bar, int(round(result['projected_percent'])))
        if not result['remaining_weight']:
            text = f"Course complete: {result['projected_percent']:.1f}% · {result['projected_letter']}."
        else:
            text = (f"Projected final: {result['projected_percent']:.1f}% · {result['projected_letter']} "
                    f"({result['projected_gpa_points']:.2f} GPA points). "
                    f"Assumes {result['remaining_score']:g}% across all remaining {result['remaining_weight']:g}%.")
        count = len(self._active_scenario(course['id']))
        if count:
            text = f"Projected final: {result['projected_percent']:.1f}% · {result['projected_letter']}. Using {count} component override(s)."
        self.what_if_result.setText(text + ' The scenario is a preview.')

    def _show_error(self, error):
        QMessageBox.warning(self, 'Could not save', str(error))

    def _add_course(self):
        dialog = CourseDialog(self, semester=self.semester.currentData() or '')
        if dialog.exec_() == QDialog.Accepted:
            try:
                course = self.store.add_course(*dialog.values(), semester=dialog.semester_name())
                self.reload(course['id'])
                self.changed.emit()
            except ValueError as exc:
                self._show_error(exc)

    def _edit_course(self):
        course = self._selected_course()
        if not course:
            return
        dialog = CourseDialog(self, course)
        if dialog.exec_() == QDialog.Accepted:
            try:
                self.store.update_course(course['id'], *dialog.values(), semester=dialog.semester_name())
                self.reload(course['id'])
                self.changed.emit()
            except ValueError as exc:
                self._show_error(exc)

    def _delete_course(self):
        course = self._selected_course()
        if not course:
            return
        answer = QMessageBox.question(self, 'Delete course?',
            f"Delete {course['name']} and all of its grade components? This does not change Registrar records.")
        if answer == QMessageBox.Yes:
            self.store.delete_course(course['id'])
            self.reload()
            self.changed.emit()

    def _archive_course(self):
        course = self._selected_course()
        if course:
            self.store.archive_course(course['id'], not course.get('archived'))
            self.reload()
            self.changed.emit()

    def _active_scenario(self, course_id):
        return {item['id']: self._scenario[item['id']] for item in self.store.assessments(course_id)
                if item['score'] is None and item['id'] in self._scenario}

    def _edit_scenario(self):
        course = self._selected_course()
        if not course:
            return
        pending = [item for item in self.store.assessments(course['id']) if item['score'] is None]
        if not pending:
            self.what_if_result.setText('This course has no ungraded components.')
            return
        choices = {f"{i+1}. {item['name']} · {item['weight']:g}% weight": item['id']
                   for i, item in enumerate(pending)}
        choice, ok = QInputDialog.getItem(self, 'Component scenario', 'Ungraded component', list(choices), 0, False)
        if ok:
            identity = choices[choice]
            value, ok = QInputDialog.getDouble(self, 'Component scenario', 'Hypothetical percentage (-1 clears)',
                self._scenario.get(identity, self.what_if_score.value()), -1, 100, 1)
            if ok:
                if value < 0:
                    self._scenario.pop(identity, None)
                else:
                    self._scenario[identity] = value
                self._update_what_if()

    def _paste_scores(self):
        course = self._selected_course()
        if not course:
            return
        values, ok = QInputDialog.getMultiLineText(self, 'Paste scores',
            'Paste one score per line, starting at the selected component. An empty line clears a score.')
        if not ok or not values:
            return
        row = max(0, self.table.currentRow())
        items = self.store.assessments(course['id'])[row:]
        scores = values.splitlines()
        if len(scores) > len(items):
            self._show_error('There are more pasted scores than available components.')
            return
        try:
            self.store.set_scores((item['id'], score) for item, score in zip(items, scores))
            self.reload(course['id'])
            self.changed.emit()
        except ValueError as exc:
            self._show_error(str(exc))

    def _weight_template(self):
        course = self._selected_course()
        if not course:
            return
        text, ok = QInputDialog.getMultiLineText(self, 'Add weight template',
            'Enter one component per line as name and weight, separated by a tab.',
            'Assignments\t30\nMidterm\t30\nFinal\t40')
        if not ok or not text.strip():
            return
        try:
            rows = [tuple(part.strip() for part in line.split('\t', 1)) for line in text.splitlines() if line.strip()]
            self.store.add_weight_template(course['id'], rows)
            self.reload(course['id'])
            self.changed.emit()
        except ValueError as exc:
            self._show_error(str(exc))

    def _add_component(self):
        course = self._selected_course()
        if not course:
            return
        dialog = ComponentDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            try:
                self.store.add_assessment(course['id'], *dialog.values())
                self.reload(course['id'])
                self.changed.emit()
            except ValueError as exc:
                self._show_error(exc)

    def _edit_component(self, *_):
        course, item = self._selected_course(), self._selected_component()
        if not course or not item:
            return
        dialog = ComponentDialog(self, item)
        if dialog.exec_() == QDialog.Accepted:
            try:
                self.store.update_assessment(item['id'], *dialog.values())
                self.reload(course['id'])
                self.changed.emit()
            except ValueError as exc:
                self._show_error(exc)

    def _delete_component(self):
        course, item = self._selected_course(), self._selected_component()
        if not course or not item:
            return
        answer = QMessageBox.question(self, 'Delete component?',
                                      f"Delete {item['name']} from this estimate?")
        if answer == QMessageBox.Yes:
            self.store.delete_assessment(item['id'])
            self.reload(course['id'])
            self.changed.emit()


class GpaSummaryCard(QFrame):
    """Calm Glass side-by-side Courses & GPA panel matching the HTML Study & GPA module."""

    manage_requested = pyqtSignal()
    changed = pyqtSignal()

    def __init__(self, store=None, parent=None):
        super().__init__(parent)
        self.store = store or GpaStore()
        self._courses = []
        role(self, 'panel')

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(label('Courses & GPA', 'section'))
        self.course_picker = QComboBox()
        self.course_picker.setMinimumWidth(100)
        self.course_picker.setMaximumWidth(175)
        self.course_picker.setAccessibleName('Active GPA course')
        self.course_picker.currentIndexChanged.connect(lambda _idx: self._render_course())
        title_row.addWidget(self.course_picker)
        title_row.addStretch(1)
        titles.addLayout(title_row)
        self.subtitle = label('Track graded work · Estimate separated from official GPA', 'muted')
        self.subtitle.setWordWrap(True)
        titles.addWidget(self.subtitle)
        top.addLayout(titles, 1)

        kpi_avg = role(QFrame(), 'kpiSuccessCard')
        avg_box = QVBoxLayout(kpi_avg)
        avg_box.setContentsMargins(10, 6, 10, 6)
        avg_box.setSpacing(1)
        avg_box.addWidget(label('Graded Avg', 'muted'))
        self.avg_value = label('—', 'kpiSuccessVal')
        avg_box.addWidget(self.avg_value)
        top.addWidget(kpi_avg)

        kpi_gpa = role(QFrame(), 'kpiAccentCard')
        gpa_box = QVBoxLayout(kpi_gpa)
        gpa_box.setContentsMargins(10, 6, 10, 6)
        gpa_box.setSpacing(1)
        gpa_box.addWidget(label('Est. Sem GPA', 'eyebrow'))
        self.sem_gpa_value = label('—', 'kpiAccentVal')
        gpa_box.addWidget(self.sem_gpa_value)
        top.addWidget(kpi_gpa)
        layout.addLayout(top)

        self.table = QTableWidget(0, 4)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setHorizontalHeaderLabels(['Component', 'Weight', 'Score', 'Contribution'])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 4):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.table.setMinimumHeight(140)
        layout.addWidget(self.table, 1)

        self.empty_box = role(QFrame(), 'insetCard')
        eb = QVBoxLayout(self.empty_box)
        eb.setContentsMargins(14, 14, 14, 14)
        eb.setSpacing(6)
        eb.addWidget(label('No courses tracked yet', 'section'))
        eb.addWidget(label('Add a course and assessment weights in Courses & GPA to unlock live average & what-if projections.', 'muted'))
        self.empty_box.hide()
        layout.addWidget(self.empty_box)

        whatif = role(QFrame(), 'insetCard')
        wc = QVBoxLayout(whatif)
        wc.setContentsMargins(12, 10, 12, 10)
        wc.setSpacing(6)
        wt_top = QHBoxLayout()
        wt_top.addWidget(label('WHAT-IF SCENARIO (DOES NOT OVERWRITE GRADES)', 'eyebrow'), 1)
        self.whatif_projected = label('Projected final: —', 'section')
        wt_top.addWidget(self.whatif_projected)
        wc.addLayout(wt_top)

        slider_row = QHBoxLayout()
        slider_row.setSpacing(8)
        slider_row.addWidget(label('If remaining work =', 'muted'))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(40, 100)
        self.slider.setValue(86)
        self.slider.setAccessibleName('Hypothetical remaining work percentage')
        self.slider.valueChanged.connect(lambda _v: self._update_whatif())
        slider_row.addWidget(self.slider, 1)
        self.slider_val = label('86%', 'section')
        self.slider_val.setFont(QFont(MONO_FONT, 10, QFont.Bold))
        self.slider_val.setMinimumWidth(40)
        self.slider_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        slider_row.addWidget(self.slider_val)
        wc.addLayout(slider_row)

        self.whatif_bar = QProgressBar()
        self.whatif_bar.setRange(0, 100)
        self.whatif_bar.setValue(0)
        self.whatif_bar.setTextVisible(False)
        self.whatif_bar.setFixedHeight(5)
        wc.addWidget(self.whatif_bar)
        layout.addWidget(whatif)

        foot = QHBoxLayout()
        self.foot_note = label('Open Courses & GPA to add or edit grades inline.', 'muted')
        self.foot_note.setWordWrap(True)
        foot.addWidget(self.foot_note, 1)
        manage_btn = role(QPushButton('Edit courses && grades →'), 'quiet')
        manage_btn.setFixedHeight(30)
        manage_btn.setCursor(Qt.PointingHandCursor)
        manage_btn.clicked.connect(self.manage_requested.emit)
        foot.addWidget(manage_btn)
        layout.addLayout(foot)

        self.reload()

    def reload(self):
        prev_id = self.course_picker.currentData()
        self._courses = self.store.courses(include_archived=False)
        self.course_picker.blockSignals(True)
        self.course_picker.clear()
        for c in self._courses:
            self.course_picker.addItem(c['name'], c['id'])
        idx = self.course_picker.findData(prev_id)
        self.course_picker.setCurrentIndex(max(0, idx) if self._courses else -1)
        self.course_picker.blockSignals(False)

        sem = self.store.semester_summary(include_archived=False)
        self.sem_gpa_value.setText('—' if sem['estimated_gpa'] is None else f"{sem['estimated_gpa']:.2f} / 4.00")
        self._render_course()

    def _render_course(self):
        cid = self.course_picker.currentData()
        self.table.setRowCount(0)
        if not cid:
            self.table.hide()
            self.empty_box.show()
            self.avg_value.setText('—')
            self.subtitle.setText('Track graded work · Estimate separated from official GPA')
            self.slider.setEnabled(False)
            self.whatif_projected.setText('Projected final: —')
            animate_progress(self.whatif_bar, 0)
            return

        self.empty_box.hide()
        self.table.show()
        self.slider.setEnabled(True)
        summary = self.store.summary(cid)
        self.subtitle.setText(f"{summary['graded_weight']:g}% of course graded · {summary['earned_points']:.1f} earned points")
        self.avg_value.setText('—' if summary['current_percent'] is None else f"{summary['current_percent']:.1f}%")

        fg = QColor(current_palette()['text'])
        muted_fg = QColor(current_palette()['muted'])
        for row, item in enumerate(summary['items'][:6]):
            self.table.insertRow(row)
            name_i = QTableWidgetItem(item['name'])
            wt_i = QTableWidgetItem(f"{item['weight']:g}%")
            if item['score'] is None:
                sc_txt, ct_txt = 'Not graded', '—'
            else:
                sc_txt = item.get('score_input') or f"{item['score']:g}%"
                ct_txt = f"{item['weight'] * item['score'] / 100:.1f} / {item['weight']:g}"
            sc_i = QTableWidgetItem(sc_txt)
            ct_i = QTableWidgetItem(ct_txt)
            for col, cell in enumerate((name_i, wt_i, sc_i, ct_i)):
                cell.setForeground(muted_fg if col == 1 else fg)
                if col == 3:
                    cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(row, col, cell)
        self._update_whatif()

    def _update_whatif(self):
        val = int(self.slider.value())
        self.slider_val.setText(f'{val}%')
        cid = self.course_picker.currentData()
        if not cid:
            return
        try:
            res = self.store.what_if(cid, float(val))
            self.whatif_projected.setText(f"Projected final: {res['projected_percent']:.1f}% ({res['projected_letter']})")
            animate_progress(self.whatif_bar, int(round(res['projected_percent'])))
        except Exception:
            self.whatif_projected.setText('Projected final: —')
