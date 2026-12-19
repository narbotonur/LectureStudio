"""Daily habit check-in and current-week consistency view."""
import datetime as dt

from PyQt5.QtCore import QDate, QTime, Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog,
                             QDialogButtonBox, QDoubleSpinBox, QFormLayout, QFrame,
                             QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu,
                             QMessageBox, QProgressBar, QPushButton, QScrollArea,
                             QSizePolicy, QTimeEdit, QVBoxLayout, QWidget)

from annie.gui.animations import (GlassInteractiveFrame, animate_dialog_in,
                                  animate_height, animate_progress)
from annie.gui.design import apply_theme, current_palette, label, role
from annie.habits import (ANCHOR_LABELS, DAY_NAMES, ROUTINES, HabitStore, TZ,
                          paused, progress_level, schedule_for, schedule_text, scheduled)


def _metric(title, card_role='panel', val_role='section'):
    card = role(QFrame(), card_role)
    box = QVBoxLayout(card)
    box.setContentsMargins(14, 10, 14, 10)
    box.setSpacing(2)
    box.addWidget(label(title, 'muted'))
    value = label('—', val_role)
    box.addWidget(value)
    return card, value


def _date_edit(day):
    field = QDateEdit(QDate(day.year, day.month, day.day))
    field.setCalendarPopup(True)
    field.setDisplayFormat('yyyy-MM-dd')
    return field


def _plain_label(text, kind=''):
    lbl = label(text, kind)
    lbl.setTextFormat(Qt.PlainText)
    lbl.setWordWrap(True)
    lbl.setMinimumWidth(0)
    return lbl


class HabitDialog(QDialog):
    def __init__(self, parent=None, habit=None):
        super().__init__(parent)
        self.setWindowTitle('Edit habit' if habit else 'Add habit')
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 6, 0)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        form = QFormLayout()
        self.name = QLineEdit(habit['name'] if habit else '')
        self.name.setPlaceholderText('Review lecture notes')
        self.kind = QComboBox()
        self.kind.addItem('Done / not done', 'done')
        self.kind.addItem('Minutes', 'minutes')
        self.kind.addItem('Count', 'count')
        if habit:
            self.kind.setCurrentIndex(self.kind.findData(habit['kind']))
        self.target = QDoubleSpinBox()
        self.target.setRange(.1, 1_000_000)
        self.target.setDecimals(1)
        self.target.setValue(habit['target'] if habit else 1)
        self.unit = QLineEdit(habit['unit'] if habit and habit['kind'] == 'count' else '')
        self.unit.setPlaceholderText('pages, problems, glasses…')
        form.addRow('Habit', self.name)
        form.addRow('Measure', self.kind)
        form.addRow('Daily target', self.target)
        form.addRow('Unit', self.unit)
        self.minimum = QDoubleSpinBox()
        self.ideal = QDoubleSpinBox()
        for field in (self.minimum, self.ideal):
            field.setRange(.1, 1_000_000)
            field.setDecimals(1)
        self.minimum.setValue(habit.get('minimum_target', habit['target']) if habit else 1)
        self.ideal.setValue(habit.get('ideal_target', habit['target']) if habit else 1)
        self.routine = QComboBox()
        for value in ROUTINES:
            self.routine.addItem(value.title(), value)
        self.routine.setCurrentIndex(self.routine.findData(habit.get('routine', 'flexible') if habit else 'flexible'))
        self.anchor = QComboBox()
        for value, title in ANCHOR_LABELS.items():
            self.anchor.addItem(title, value)
        self.anchor.setCurrentIndex(self.anchor.findData(habit.get('anchor', '') if habit else ''))
        self.duration = QDoubleSpinBox()
        self.duration.setRange(1, 1440)
        self.duration.setSuffix(' min')
        self.duration.setValue(habit.get('duration_minutes', 15) if habit else 15)
        form.addRow('Minimum on a busy day', self.minimum)
        form.addRow('Ideal target', self.ideal)
        form.addRow('Routine', self.routine)
        form.addRow('Anchor', self.anchor)
        form.addRow('Time to reserve', self.duration)
        layout.addLayout(form)
        layout.addWidget(label('Planned days', 'section'))
        today = dt.datetime.now(TZ).date()
        self.effective = _date_edit(today) if habit else None
        if habit:
            earliest = habit.get('created_day', today)
            self.effective.setMinimumDate(QDate(earliest.year, earliest.month, earliest.day))
            layout.addWidget(label('Apply schedule changes from'))
            layout.addWidget(self.effective)
            for effective, _, _ in habit.get('schedule_changes', ()):
                if effective > today:
                    layout.addWidget(label(f'A schedule change is already saved for {effective:%d %b %Y}.'))
                    break
        days = QHBoxLayout()
        self.days = []
        mask, preferred = schedule_for(habit, today) if habit else (127, '')
        for index, name in enumerate(DAY_NAMES):
            box = QCheckBox(name)
            box.setChecked(bool(mask & (1 << index)))
            self.days.append(box)
            days.addWidget(box)
        layout.addLayout(days)
        timing = QHBoxLayout()
        self.timed = QCheckBox('Preferred time')
        self.timed.setChecked(bool(preferred))
        self.time = QTimeEdit()
        self.time.setDisplayFormat('HH:mm')
        self.time.setTime(QTime.fromString(preferred, 'HH:mm') if preferred else QTime(18, 0))
        self.time.setEnabled(self.timed.isChecked())
        self.timed.toggled.connect(self.time.setEnabled)
        timing.addWidget(self.timed)
        timing.addWidget(self.time)
        timing.addStretch()
        layout.addLayout(timing)
        note = label('Minimum ≤ daily target ≤ ideal. Time to reserve is independent of pages or repetitions. Anchors group your routine; preferred time is optional.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.target.valueChanged.connect(self._target_changed)
        self._kind_changed()
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        available = self.screen().availableGeometry()
        self.resize(min(500, available.width() - 28), min(665, available.height() - 48))
        apply_theme(self)

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)

    def _kind_changed(self):
        kind = self.kind.currentData()
        self.target.setEnabled(kind != 'done')
        self.minimum.setEnabled(kind != 'done')
        self.ideal.setEnabled(kind != 'done')
        self.unit.setEnabled(kind == 'count')
        self.target.setSuffix(' min' if kind == 'minutes' else '')
        if kind == 'done':
            self.target.setValue(1)
            self.minimum.setValue(1)
            self.ideal.setValue(1)

    def _target_changed(self, value):
        if self.minimum.value() > value:
            self.minimum.setValue(value)
        if self.ideal.value() < value:
            self.ideal.setValue(value)

    def values(self):
        mask = sum(1 << index for index, box in enumerate(self.days) if box.isChecked())
        preferred = self.time.time().toString('HH:mm') if self.timed.isChecked() else ''
        return (self.name.text(), self.kind.currentData(), self.target.value(),
                self.unit.text(), mask, preferred)

    def routine_values(self):
        return {'routine': self.routine.currentData(), 'anchor': self.anchor.currentData(),
                'minimum_target': self.minimum.value(), 'ideal_target': self.ideal.value(),
                'duration_minutes': self.duration.value()}

    def schedule_date(self):
        return self.effective.date().toPyDate() if self.effective else None


class CheckInDialog(QDialog):
    def __init__(self, habit, day, today, store, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Edit routine check-in')
        self.habit, self.store = habit, store
        form = QFormLayout(self)
        name = label('')
        name.setTextFormat(Qt.PlainText)
        name.setText(habit['name'])
        form.addRow(name)
        self.when = _date_edit(day)
        first = habit['created_day']
        self.when.setMinimumDate(QDate(first.year, first.month, first.day))
        self.when.setMaximumDate(QDate(today.year, today.month, today.day))
        form.addRow('Date', self.when)
        if habit['kind'] == 'done':
            self.amount = QCheckBox('Done')
            form.addRow(self.amount)
        else:
            self.amount = QDoubleSpinBox()
            self.amount.setRange(0, 1_000_000)
            self.amount.setDecimals(1)
            self.amount.setSuffix(' ' + habit['unit'])
            form.addRow('Total progress', self.amount)
        self.status = label('')
        self.status.setWordWrap(True)
        form.addRow(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.when.dateChanged.connect(self._load_day)
        self._load_day()
        apply_theme(self)

    def showEvent(self, event):
        super().showEvent(event)
        animate_dialog_in(self)

    def _load_day(self):
        day = self.when.date().toPyDate()
        try:
            value = self.store.progress(self.habit['id'], day, day + dt.timedelta(days=1)).get(day, 0)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        if self.habit['kind'] == 'done':
            self.amount.setChecked(bool(value))
        else:
            self.amount.setValue(value)
        self.status.setText('This date is outside the planned schedule. You can still save a check-in.'
                            if not scheduled(self.habit, day) else '')

    def _save(self):
        value = self.amount.isChecked() if self.habit['kind'] == 'done' else self.amount.value()
        try:
            self.store.set_progress(self.habit['id'], self.when.date().toPyDate(), value)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.accept()


class CompactRoutineWidget(QWidget):
    """Calm Glass routine cards shared by Today and Studio Home quick check-ins."""
    changed = pyqtSignal()

    def __init__(self, parent=None, store=None):
        super().__init__(parent)
        self.store = store or HabitStore()
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(8)
        self.reload()

    def reload(self):
        while self.box.count():
            item = self.box.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self.today = dt.datetime.now(TZ).date()
        self.groups = self.store.today_routines(self.today)
        populated = False
        for group, habits in self.groups.items():
            if not habits:
                continue
            populated = True
            self.box.addWidget(label(group.upper(), 'eyebrow'))
            for habit in habits:
                card = GlassInteractiveFrame(radius=12.0)
                role(card, 'insetCard')
                card_box = QVBoxLayout(card)
                card_box.setContentsMargins(12, 9, 12, 9)
                card_box.setSpacing(6)

                top = QHBoxLayout()
                top.setSpacing(8)
                copy = QVBoxLayout()
                copy.setSpacing(1)
                copy.addWidget(_plain_label(habit['name'], 'section'))

                val = float(habit.get('value') or 0.0)
                target = max(1.0, float(habit.get('target') or 1.0))
                min_target = float(habit.get('minimum_target') or target)
                unit = (habit.get('unit') or '').strip()
                anchor = ANCHOR_LABELS.get(habit.get('anchor') or '', '').strip()
                meta_parts = []
                if anchor:
                    meta_parts.append(anchor)
                if habit['kind'] == 'done':
                    meta_parts.append('Daily check-in')
                else:
                    meta_parts.append(f"min {min_target:g}{(' ' + unit) if unit else ''}")
                copy.addWidget(_plain_label(' · '.join(meta_parts), 'muted'))
                top.addLayout(copy, 1)

                amount = 5 if habit['kind'] == 'minutes' else 1
                done = habit['kind'] == 'done'
                met_min = val >= min_target
                btn_label = ('Undo' if val else 'Done') if done else f"+{amount:g}{(' ' + unit) if unit else ''}"
                action = role(QPushButton(btn_label.replace('&', '&&')), 'pillSuccess' if met_min else 'pillAccent')
                action.setFixedHeight(28)
                action.setCursor(Qt.PointingHandCursor)
                action.setAccessibleName(f"{habit['name']}: {btn_label}")
                action.clicked.connect(lambda checked=False, h=habit, a=amount: self._checkin(h, a))
                top.addWidget(action)
                card_box.addLayout(top)

                bar_row = QHBoxLayout()
                bar_row.setSpacing(8)
                bar = role(QProgressBar(), 'routineProgress')
                bar.setProperty('met', met_min)
                bar.setRange(0, 100)
                pct = 100 if (done and val > 0) else min(100, int(round(100.0 * val / target)))
                bar.setValue(pct)
                bar.setTextVisible(False)
                bar.setFixedHeight(5)
                bar_row.addWidget(bar, 1)
                ratio_txt = ('1/1' if val > 0 else '0/1') if done else f"{val:g}/{target:g}"
                bar_row.addWidget(_plain_label(ratio_txt, 'muted'))
                card_box.addLayout(bar_row)

                self.box.addWidget(card)
        if not populated:
            empty = role(QFrame(), 'insetCard')
            eb = QVBoxLayout(empty)
            eb.setContentsMargins(12, 10, 12, 10)
            eb.addWidget(_plain_label('No routines planned today. Add habits from Manage routines.', 'muted'))
            self.box.addWidget(empty)

    def _checkin(self, habit, amount):
        try:
            if habit['kind'] == 'done':
                self.store.set_progress(habit['id'], self.today, 0 if habit['value'] else 1)
            else:
                self.store.increment_progress(habit['id'], self.today, amount)
            self.reload()
            self.changed.emit()
        except ValueError as exc:
            QMessageBox.warning(self, 'Could not save check-in', str(exc))


class HabitTrackerPage(QWidget):
    changed = pyqtSignal()

    def __init__(self, parent=None, store=None):
        super().__init__(parent)
        self.store = store or HabitStore()
        self.today = dt.datetime.now(TZ).date()
        self._week = None
        self._selected_id = None
        self._cards_by_id = {}
        self._progress_bars = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 6, 8)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label('Routines', 'title'))
        subtitle = label('Keep a minimum for busy days and a normal goal for steady progress.', 'muted')
        subtitle.setWordWrap(True)
        titles.addWidget(subtitle)
        heading.addLayout(titles, 1)
        self.add_button = role(QPushButton('+ Add habit'), 'primary')
        self.add_button.setFixedHeight(36)
        self.add_button.setCursor(Qt.PointingHandCursor)
        self.add_button.clicked.connect(self._add)
        heading.addWidget(self.add_button)
        layout.addLayout(heading)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.today_card, self.today_value = _metric('Minimum met today', 'kpiSuccessCard', 'kpiSuccessVal')
        self.week_card, self.week_value = _metric('Normal goal met today', 'kpiAccentCard', 'kpiAccentVal')
        self.count_card, self.count_value = _metric('Active habits', 'panel', 'section')
        for card in (self.today_card, self.week_card, self.count_card):
            stats.addWidget(card, 1)
        layout.addLayout(stats)

        today_header = QHBoxLayout()
        today_header.setSpacing(8)
        today_header.addWidget(label('Today’s check-in', 'section'), 1)
        self.edit_button = role(QPushButton('Edit selected'), 'quiet')
        self.edit_button.setFixedHeight(32)
        self.edit_button.clicked.connect(self._edit)
        self.manage_button = role(QPushButton('Manage habit'), 'quiet')
        self.manage_button.setFixedHeight(32)
        menu = QMenu(self.manage_button)
        menu.addAction('Edit past check-in…', self._past_checkin)
        menu.addAction('Pause habit…', self._pause)
        self.resume_action = menu.addAction('Resume today', self._resume)
        menu.addSeparator()
        menu.addAction('Delete selected…', self._delete)
        self.manage_button.setMenu(menu)
        today_header.addWidget(self.edit_button)
        today_header.addWidget(self.manage_button)
        layout.addLayout(today_header)

        self._cards_host = QWidget()
        self._cards_host.setObjectName('homeContent')
        self._cards_grid = QGridLayout(self._cards_host)
        self._cards_grid.setContentsMargins(0, 0, 2, 0)
        self._cards_grid.setSpacing(10)
        layout.addWidget(self._cards_host)

        self.week_toggle = role(QPushButton('Show this week ▾'), 'quiet')
        self.week_toggle.setCheckable(True)
        self.week_toggle.setFixedHeight(34)
        self.week_toggle.setCursor(Qt.PointingHandCursor)
        layout.addWidget(self.week_toggle)

        self.week_panel = role(QFrame(), 'toolGroup')
        self.week_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.week_panel.setMaximumHeight(0)
        self.week_panel.setVisible(False)
        self._week_layout = QVBoxLayout(self.week_panel)
        self._week_layout.setContentsMargins(14, 12, 14, 12)
        self._week_layout.setSpacing(6)
        self._week_grid = QGridLayout()
        self._week_grid.setSpacing(6)
        self._week_layout.addLayout(self._week_grid)
        layout.addWidget(self.week_panel)

        self.week_toggle.toggled.connect(self._toggle_week_panel)

        self.feedback = label('Progress is saved locally on this laptop.', 'muted')
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        self.reload()

    def _toggle_week_panel(self, checked):
        self.week_toggle.setText('Hide this week ▴' if checked else 'Show this week ▾')
        if checked:
            self.week_panel.setMinimumHeight(0)
            self.week_panel.setMaximumHeight(16777215)
            self.week_panel.setVisible(True)
            self.week_panel.adjustSize()
            target_h = max(140, min(320, self.week_panel.sizeHint().height()))
            self.week_panel.setMaximumHeight(0)
            animate_height(self.week_panel, target_h, duration=210,
                           on_done=lambda: (self.week_panel.setMinimumHeight(0), self.week_panel.setMaximumHeight(16777215)))
        else:
            animate_height(self.week_panel, 0, duration=180,
                           on_done=lambda: self.week_panel.setVisible(False))

    @staticmethod
    def _goal(habit):
        if habit['kind'] == 'done':
            return 'Daily done target'
        return (f"Min {habit['minimum_target']:g} · Goal {habit['target']:g} · "
                f"Ideal {habit['ideal_target']:g} {habit['unit']}")

    @staticmethod
    def _value(habit, value):
        if habit['kind'] == 'done':
            return 'Done' if value else 'Not done'
        return f"{value:g} {habit['unit']} · {progress_level(habit, value)}"

    def _rebuild_cards_grid(self):
        habits = self._week['habits'] if self._week else []
        while self._cards_grid.count():
            item = self._cards_grid.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._cards_by_id = {}
        self._progress_bars = {}

        if not habits:
            empty = role(QFrame(), 'panel')
            eb = QVBoxLayout(empty)
            eb.setContentsMargins(18, 22, 18, 22)
            eb.setSpacing(8)
            eb.addWidget(_plain_label('No habits tracked yet.', 'section'))
            eb.addWidget(_plain_label('Create your first daily routine to track quiet mornings, study drills, or reading goals.', 'muted'))
            add_btn = role(QPushButton('+ Create first habit'), 'primary')
            add_btn.setFixedWidth(180)
            add_btn.clicked.connect(self._add)
            eb.addWidget(add_btn)
            self._cards_grid.addWidget(empty, 0, 0)
            return

        cols = 1 if self.width() < 680 else 2
        for c in range(cols):
            self._cards_grid.setColumnStretch(c, 1)

        for idx, habit in enumerate(habits):
            hid = habit['id']
            value = float(habit['values'].get(self.today, 0.0))
            is_planned = scheduled(habit, self.today)
            is_paused = paused(habit, self.today)
            min_t = float(habit.get('minimum_target') or habit['target'] or 1.0)
            target = max(1.0, float(habit['target'] or 1.0))
            met_min = value >= min_t
            met_goal = value >= target
            is_sel = (hid == self._selected_id)

            card = GlassInteractiveFrame(clickable=True, radius=14.0)
            role(card, 'routineCardDone' if met_min else 'routineCard')
            card.setProperty('selected', is_sel)
            card.clicked.connect(lambda h_id=hid: self._select_habit(h_id))
            card.double_clicked.connect(lambda h_id=hid: (self._select_habit(h_id), self._edit()))
            box = QVBoxLayout(card)
            box.setContentsMargins(14, 12, 14, 12)
            box.setSpacing(8)

            top = QHBoxLayout()
            top.setSpacing(8)
            title_col = QVBoxLayout()
            title_col.setSpacing(2)
            title_col.addWidget(_plain_label(habit['name'], 'section'))
            r_parts = [habit['routine'].title()]
            if habit.get('anchor'):
                r_parts.append(ANCHOR_LABELS[habit['anchor']])
            days_mask, _ = schedule_for(habit, self.today)
            r_parts.append(schedule_text(days_mask))
            title_col.addWidget(_plain_label(' · '.join(r_parts), 'muted'))
            top.addLayout(title_col, 1)

            if is_paused:
                badge = role(QLabel('Paused'), 'pillMuted')
            elif not is_planned:
                badge = role(QLabel('Off today'), 'pillMuted')
            elif value >= float(habit.get('ideal_target') or target):
                badge = role(QLabel('Ideal ✓'), 'pillSuccess')
            elif met_goal:
                badge = role(QLabel('Goal ✓'), 'pillSuccess')
            elif met_min:
                badge = role(QLabel('Min ✓'), 'pillSuccess')
            else:
                badge = role(QLabel('Pending'), 'pillWarn')
            top.addWidget(badge, 0, Qt.AlignTop)
            box.addLayout(top)

            bar_row = QHBoxLayout()
            bar_row.setSpacing(8)
            bar = role(QProgressBar(), 'routineProgress')
            bar.setProperty('met', met_min)
            bar.setRange(0, 100)
            pct = 100 if (habit['kind'] == 'done' and value > 0) else min(100, int(round(100.0 * value / target)))
            bar.setValue(pct)
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            bar_row.addWidget(bar, 1)
            progress_txt = ('1 / 1' if value > 0 else '0 / 1') if habit['kind'] == 'done' else f"{value:g} / {target:g} {habit['unit']}"
            bar_row.addWidget(_plain_label(progress_txt, 'muted'))
            box.addLayout(bar_row)
            self._progress_bars[hid] = bar

            box.addWidget(_plain_label(self._goal(habit), 'muted'))

            act_row = QHBoxLayout()
            act_row.setSpacing(6)
            if is_planned:
                if habit['kind'] == 'done':
                    quick = role(QPushButton('Undo' if value else 'Mark done'), 'pillSuccess' if value else 'pillAccent')
                    quick.setFixedHeight(28)
                    quick.setCursor(Qt.PointingHandCursor)
                    quick.clicked.connect(lambda checked=False, h=habit, v=value: (
                        self._select_habit(h['id']),
                        self._save_progress(h, 0 if v else 1),
                    ))
                    act_row.addWidget(quick)
                else:
                    inc = 5 if habit['kind'] == 'minutes' else 1
                    quick = role(QPushButton(f"+{inc:g} {habit['unit']}".strip()), 'pillSuccess' if met_min else 'pillAccent')
                    quick.setFixedHeight(28)
                    quick.setCursor(Qt.PointingHandCursor)
                    quick.setAccessibleName(f"Add {inc:g} {habit['unit']} to {habit['name']}")
                    quick.clicked.connect(lambda checked=False, h=habit, a=inc: (
                        self._select_habit(h['id']),
                        self._increment(h, a),
                    ))
                    set_btn = role(QPushButton('Set…'), 'chip')
                    set_btn.setFixedHeight(28)
                    set_btn.setCursor(Qt.PointingHandCursor)
                    set_btn.setAccessibleName(f"Set progress for {habit['name']}")
                    set_btn.clicked.connect(lambda checked=False, h=habit: (
                        self._select_habit(h['id']),
                        self._edit_checkin(h, self.today),
                    ))
                    act_row.addWidget(quick)
                    act_row.addWidget(set_btn)
            else:
                off = role(QPushButton('Paused' if is_paused else 'Not planned'), 'quiet')
                off.setEnabled(False)
                off.setFixedHeight(28)
                act_row.addWidget(off)

            act_row.addStretch(1)
            edit_one = role(QPushButton('Edit'), 'quiet')
            edit_one.setFixedHeight(28)
            edit_one.setCursor(Qt.PointingHandCursor)
            edit_one.clicked.connect(lambda checked=False, h_id=hid: (self._select_habit(h_id), self._edit()))
            act_row.addWidget(edit_one)
            box.addLayout(act_row)

            self._cards_by_id[hid] = card
            self._cards_grid.addWidget(card, idx // cols, idx % cols)

        row_after = (len(habits) + cols - 1) // cols
        self._cards_grid.setRowStretch(row_after, 1)

    def _rebuild_week_matrix(self):
        while self._week_grid.count():
            item = self._week_grid.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        habits = self._week['habits'] if self._week else []
        days = self._week['days'] if self._week else []
        self._week_grid.setColumnStretch(0, 2)
        for col in range(1, 8):
            self._week_grid.setColumnStretch(col, 1)

        head_habit = label('Habit', 'eyebrow')
        self._week_grid.addWidget(head_habit, 0, 0)
        for col, name in enumerate(DAY_NAMES, 1):
            is_today = (col - 1 < len(days) and days[col - 1] == self.today)
            day_lbl = label(name, 'pillAccent' if is_today else 'eyebrow')
            day_lbl.setAlignment(Qt.AlignCenter)
            self._week_grid.addWidget(day_lbl, 0, col, Qt.AlignCenter)

        for r, habit in enumerate(habits, 1):
            name_lbl = _plain_label(habit['name'], 'section')
            self._week_grid.addWidget(name_lbl, r, 0)
            for col, day in enumerate(days, 1):
                if day < habit['created_day'] or not scheduled(habit, day):
                    value = habit['values'].get(day, 0)
                    text = '✓' if value else '—'
                    pill_role = 'pillSuccess' if value else 'pillMuted'
                elif day > self.today:
                    text = '○'
                    pill_role = 'pillMuted'
                else:
                    value = habit['values'].get(day, 0)
                    ratio = min(1.0, value / max(1.0, habit['target']))
                    if ratio >= 1.0:
                        text = '✓'
                        pill_role = 'pillSuccess'
                    elif value > 0:
                        text = f'{ratio * 100:.0f}%'
                        pill_role = 'pillAccent'
                    else:
                        text = '·'
                        pill_role = 'pillWarn'
                cell = role(QLabel(text), pill_role)
                cell.setAlignment(Qt.AlignCenter)
                cell.setFixedSize(40, 24)
                self._week_grid.addWidget(cell, r, col, Qt.AlignCenter)

    def _select_habit(self, habit_id):
        if self._selected_id == habit_id:
            return
        self._selected_id = habit_id
        for hid, card in self._cards_by_id.items():
            sel = (hid == habit_id)
            if card.property('selected') != sel:
                card.setProperty('selected', sel)
                card.style().unpolish(card)
                card.style().polish(card)
                card.update()
        self._refresh_actions()

    def reload(self, select_id=None):
        if select_id is not None:
            self._selected_id = select_id
        self.today = dt.datetime.now(TZ).date()
        self._week = self.store.week(self.today)
        habits = sorted(self._week['habits'], key=lambda h: (ROUTINES.index(h['routine']),
                        schedule_for(h, self.today)[1] or '99:99', h['name'].casefold()))
        self._week['habits'] = habits
        due = [h for h in habits if scheduled(h, self.today) and h['created_day'] <= self.today]
        minimum = sum(h['values'].get(self.today, 0) >= h['minimum_target'] for h in due)
        normal = sum(h['values'].get(self.today, 0) >= h['target'] for h in due)
        self.today_value.setText(f'{minimum} / {len(due)}' if due else 'Free day')
        self.week_value.setText(f'{normal} / {len(due)}' if due else '—')
        self.count_value.setText(str(len(habits)))

        valid_ids = {h['id'] for h in habits}
        if self._selected_id not in valid_ids:
            self._selected_id = habits[0]['id'] if habits else None

        self._rebuild_cards_grid()
        self._rebuild_week_matrix()
        self._refresh_actions()

    def _increment(self, habit, amount):
        try:
            self.store.increment_progress(habit['id'], self.today, amount)
            self.reload(habit['id'])
            bar = self._progress_bars.get(habit['id'])
            if bar is not None:
                val = bar.value()
                bar.setValue(max(0, val - 12))
                animate_progress(bar, val)
            self.changed.emit()
        except ValueError as exc:
            self.feedback.setText(str(exc))

    def _save_progress(self, habit, value):
        try:
            self.store.set_progress(habit['id'], self.today, value)
            self.feedback.setText(f"Saved today’s progress for {habit['name']}.")
            self.reload(habit['id'])
            self.changed.emit()
        except ValueError as exc:
            self.feedback.setText(str(exc))

    def _selected(self):
        habits = self._week['habits'] if self._week else []
        for habit in habits:
            if habit['id'] == self._selected_id:
                return habit
        return habits[0] if habits else None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._week and hasattr(self, '_cards_grid'):
            want_cols = 1 if event.size().width() < 680 else 2
            cur_cols = 2 if self._cards_grid.columnStretch(1) else 1
            if want_cols != cur_cols:
                self._rebuild_cards_grid()

    def _refresh_actions(self):
        habit = self._selected()
        self.edit_button.setEnabled(bool(habit))
        self.manage_button.setEnabled(bool(habit))
        self.resume_action.setEnabled(bool(habit and paused(habit, self.today)))

    def _past_checkin(self):
        habit = self._selected()
        if habit:
            self._edit_checkin(habit, max(habit['created_day'], self.today - dt.timedelta(days=1)))

    def _edit_checkin(self, habit, day):
        dialog = CheckInDialog(habit, day, self.today, self.store, self)
        if dialog.exec_() == QDialog.Accepted:
            selected = dialog.when.date().toPyDate()
            self.feedback.setText(f'Check-in saved for {selected:%d %b %Y}.')
            self.reload(habit['id'])
            self.changed.emit()

    def _pause(self):
        habit = self._selected()
        if not habit:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Pause habit')
        form = QFormLayout(dialog)
        start = _date_edit(self.today)
        end = _date_edit(self.today + dt.timedelta(days=6))
        form.addRow('First day off', start)
        form.addRow('Last day off', end)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        apply_theme(dialog)
        while dialog.exec_() == QDialog.Accepted:
            try:
                self.store.pause(habit['id'], start.date().toPyDate(), end.date().toPyDate())
            except ValueError as exc:
                QMessageBox.warning(dialog, 'Could not pause habit', str(exc))
                continue
            self.feedback.setText(f"Habit pause saved for {habit['name']}.")
            self.reload(habit['id'])
            self.changed.emit()
            return

    def _resume(self):
        habit = self._selected()
        if habit:
            self.store.resume(habit['id'], self.today)
            self.feedback.setText(f"Habit resumed for {habit['name']}.")
            self.reload(habit['id'])
            self.changed.emit()

    def _add(self):
        dialog = HabitDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            try:
                habit = self.store.add(*dialog.values(), **dialog.routine_values())
                self.reload(habit['id'])
                self.changed.emit()
            except ValueError as exc:
                QMessageBox.warning(self, 'Could not save', str(exc))

    def _edit(self, *_):
        habit = self._selected()
        if not habit:
            return
        dialog = HabitDialog(self, habit)
        if dialog.exec_() == QDialog.Accepted:
            try:
                self.store.update(habit['id'], *dialog.values(), **dialog.routine_values(),
                                  schedule_effective_day=dialog.schedule_date())
                self.reload(habit['id'])
                self.changed.emit()
            except ValueError as exc:
                QMessageBox.warning(self, 'Could not save', str(exc))

    def _delete(self):
        habit = self._selected()
        if not habit:
            return
        if QMessageBox.question(self, 'Delete habit?',
                                f"Delete {habit['name']} and its progress history?") == QMessageBox.Yes:
            self.store.delete(habit['id'])
            self.reload()
            self.changed.emit()
