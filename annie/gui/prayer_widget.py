"""Lightweight frameless prayer card; networking stays off the Qt UI thread."""
from dataclasses import replace
from datetime import datetime, timezone
import ctypes
import time
import sys
if sys.platform == 'win32':
    import ctypes.wintypes

from PyQt5.QtCore import Qt, QEvent, QTimer, QThread, QSize, QRect, QRectF, pyqtSignal, QPropertyAnimation, QEasingCurve
from PyQt5.QtGui import QColor, QPainter, QPen, QPainterPath, QRegion
from PyQt5.QtWidgets import (QWidget, QDialog, QLabel, QPushButton, QButtonGroup, QFrame, QVBoxLayout,
                            QHBoxLayout, QFormLayout, QLineEdit, QComboBox, QSpinBox,
                            QCheckBox, QDialogButtonBox, QMessageBox, QApplication, QMenu)

from annie.gui.design import apply_theme, UI_FONT, MONO_FONT
from annie.desktop_pin import DesktopPin
from annie.gui.prayer_card import (PRAYER_ACCENTS, PrayerIcon, apply_card_theme,
                                   build_card, is_light_glass, paint_glass)
from annie.prayer_times import (PrayerStore, PrayerSettings, DISPLAY_TIMES, PRAYERS, NAMES, MADHHABS,
                                METHODS, CARD_STYLES, GLASS_THEMES, fetch_schedule, today_schedule,
                                next_prayer, local_now, refresh_due)

_HIJRI_MONTHS = {
    'muharram': 'Мухаррама',
    'safar': 'Сафара',
    'rabi al-awwal': 'Раби аль-авваль',
    "rabi' al-awwal": 'Раби аль-авваль',
    'rabi al-thani': 'Раби ас-сани',
    "rabi' al-thani": 'Раби ас-сани',
    'jumada al-awwal': 'Джумада аль-уля',
    'jumada al-thani': 'Джумада ас-сания',
    'rajab': 'Раджаба',
    "sha'ban": 'Шаабана',
    'shaban': 'Шаабана',
    'ramadan': 'Рамадана',
    'shawwal': 'Шавваля',
    "dhu al-qi'dah": 'Зуль-каада',
    'dhu al-hijjah': 'Зуль-хиджа',
}
_CITY_NAMES = {
    'astana': 'Астана',
    'almaty': 'Алматы',
    'shymkent': 'Шымкент',
    'karaganda': 'Караганда',
    'aktobe': 'Актобе',
    'taraz': 'Тараз',
    'pavlodar': 'Павлодар',
    'atyrau': 'Атырау',
    'aktau': 'Актау',
    'semey': 'Семей',
    'kostanay': 'Костанай',
    'oskemen': 'Усть-Каменогорск',
    'bishkek': 'Бишкек',
    'tashkent': 'Ташкент',
    'moscow': 'Москва',
    'kazan': 'Казань',
}


def _display_hijri(value):
    lowered = value.casefold()
    for month, localized in sorted(_HIJRI_MONTHS.items(), key=lambda item: len(item[0]), reverse=True):
        index = lowered.find(month)
        if index >= 0:
            return value[:index] + localized + value[index + len(month):]
    return value


def _prayer_interval_progress(data, current, upcoming, now):
    if not data or not current or not upcoming:
        return None
    when, name = upcoming
    local = local_now(data, now)
    prayer_day = when.astimezone(local.tzinfo).date()
    if name == 'Fajr':
        if prayer_day <= local.date():
            return None
        previous_name = 'Isha'
    else:
        if prayer_day != local.date():
            return None
        previous_name = PRAYERS[PRAYERS.index(name) - 1]
    previous = datetime.fromisoformat(current['times'][previous_name])
    duration = (when - previous).total_seconds()
    elapsed = (now - previous).total_seconds()
    if duration <= 0 or elapsed < 0:
        return None
    return min(1000, max(0, round(elapsed * 1000 / duration)))


_STYLE_PILLS = (
    ('aurora', '1. Аврора'),
    ('focus', '2. Фокус'),
    ('horizon', '3. Горизонт'),
    ('ribbon', '4. Полоса'),
)
_THEME_PILLS = (
    ('midnight', 'Ночь', '#6366F1'),
    ('aurora', 'Сияние', '#10B981'),
    ('dusk', 'Закат', '#F472B6'),
    ('frost', 'Светлый', '#DBEAFE'),
)
_RESIZE_MARGIN = 11
_WM_WINDOWPOSCHANGING = 0x0046
_SWP_NOZORDER = 0x0004
_HWND_BOTTOM = 1


class _WINDOWPOS(ctypes.Structure):
    _fields_ = [
        ('hwnd', ctypes.c_void_p),
        ('hwndInsertAfter', ctypes.c_void_p),
        ('x', ctypes.c_int),
        ('y', ctypes.c_int),
        ('cx', ctypes.c_int),
        ('cy', ctypes.c_int),
        ('flags', ctypes.c_uint),
    ]


class PrayerSettingsDialog(QDialog):
    appearance_preview = pyqtSignal(str, str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        from annie import prayer_startup
        self.original = settings
        self._selected_style = settings.card_style
        self._selected_theme = settings.glass_theme
        self.setWindowTitle('Намаз · настройки виджета')
        self.setMinimumWidth(520)
        outer = QVBoxLayout(self)
        title = QLabel('Город и расчёт времени')
        title.setProperty('role', 'section')
        outer.addWidget(title)
        form = QFormLayout()
        self.city, self.country = QLineEdit(settings.city), QLineEdit(settings.country)
        self.city.setPlaceholderText('Например: Astana')
        self.country.setPlaceholderText('Например: Kazakhstan')
        form.addRow('Город', self.city)
        form.addRow('Страна', self.country)
        self.madhhab, self.method = QComboBox(), QComboBox()
        for key, title in MADHHABS.items():
            self.madhhab.addItem(title, key)
        self.madhhab.setCurrentIndex(self.madhhab.findData(settings.madhhab))
        for key, title in METHODS.items():
            self.method.addItem(title, key)
        self.method.setCurrentIndex(self.method.findData(settings.method))
        form.addRow('Мазхаб', self.madhhab)
        form.addRow('Метод Фаджра / Иши', self.method)
        outer.addLayout(form)

        appearance_title = QLabel('Внешний вид и тема')
        appearance_title.setProperty('role', 'section')
        outer.addWidget(appearance_title)

        style_row = QHBoxLayout()
        style_row.setSpacing(6)
        style_lbl = QLabel('Стиль:')
        style_lbl.setProperty('role', 'muted')
        style_lbl.setFixedWidth(56)
        style_row.addWidget(style_lbl)
        self._style_group = QButtonGroup(self)
        self._style_group.setExclusive(True)
        self.style_buttons = {}
        for key, label_text in _STYLE_PILLS:
            btn = QPushButton(label_text)
            btn.setCheckable(True)
            btn.setChecked(key == self._selected_style)
            btn.setProperty('role', 'nav')
            btn.clicked.connect(lambda checked=False, s=key: self._pick_style(s))
            self._style_group.addButton(btn)
            self.style_buttons[key] = btn
            style_row.addWidget(btn)
        style_row.addStretch(1)
        outer.addLayout(style_row)

        theme_row = QHBoxLayout()
        theme_row.setSpacing(6)
        theme_lbl = QLabel('Тема:')
        theme_lbl.setProperty('role', 'muted')
        theme_lbl.setFixedWidth(56)
        theme_row.addWidget(theme_lbl)
        self._theme_group = QButtonGroup(self)
        self._theme_group.setExclusive(True)
        self.theme_buttons = {}
        for key, label_text, _swatch in _THEME_PILLS:
            btn = QPushButton(f'●  {label_text}')
            btn.setCheckable(True)
            btn.setChecked(key == self._selected_theme)
            btn.setProperty('role', 'nav')
            btn.clicked.connect(lambda checked=False, t=key: self._pick_theme(t))
            self._theme_group.addButton(btn)
            self.theme_buttons[key] = btn
            theme_row.addWidget(btn)
        theme_row.addStretch(1)
        outer.addLayout(theme_row)

        note = QLabel('Ханафи: Аср при тени в две длины предмета; остальные три мазхаба — '
                      'в одну длину, сверх полуденной тени. Метод Фаджра / Иши выбирается отдельно.\n\n'
                      'AlAdhan — расчётный источник, не официальное расписание ДУМК. '
                      'Сверьте время с местной мечетью. Для высоких широт применяется угловая доля ночи.')
        note.setWordWrap(True)
        note.setProperty('role', 'muted')
        outer.addWidget(note)
        offsets = QHBoxLayout()
        self.adjustments = {}
        for name in DISPLAY_TIMES:
            column = QVBoxLayout()
            column.addWidget(QLabel(NAMES[name]))
            spin = QSpinBox()
            spin.setRange(-60, 60)
            spin.setValue(settings.adjustments.get(name, 0))
            spin.setSuffix(' мин')
            spin.setToolTip('Ручная поправка к расчёту. Не заменяет сезонное расписание мечети.')
            self.adjustments[name] = spin
            column.addWidget(spin)
            offsets.addLayout(column)
        outer.addWidget(QLabel('Поправки к расчётному времени'))
        outer.addLayout(offsets)
        self.on_top = QCheckBox('Поверх других окон')
        self.on_top.setChecked(settings.always_on_top)
        self.pin_desktop = QCheckBox('Закрепить на рабочем столе Windows (под окнами приложений)')
        self.pin_desktop.setChecked(settings.desktop_pinned)
        self.pin_desktop.setEnabled(sys.platform == 'win32')
        self.pin_desktop.toggled.connect(lambda pinned: self.on_top.setEnabled(not pinned))
        self.on_top.setEnabled(not settings.desktop_pinned)
        self.autostart = QCheckBox('Показывать при входе в систему — без запуска Studio')
        self.autostart.setChecked(prayer_startup.enabled())
        outer.addWidget(self.on_top)
        outer.addWidget(self.pin_desktop)
        outer.addWidget(self.autostart)
        privacy = QLabel('В AlAdhan передаются только указанные город, страна и параметры расчёта. '
                         'GPS, IP-геолокация, микрофон и Google-аккаунт не используются. '
                         'Город сохраняется локально. Дата хиджры расчётная и может отличаться от местной.')
        privacy.setWordWrap(True)
        privacy.setProperty('role', 'muted')
        outer.addWidget(privacy)
        self.feedback = QLabel('')
        self.feedback.setWordWrap(True)
        outer.addWidget(self.feedback)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        apply_theme(self)
        self._style_pills()

    def _style_pills(self):
        pill_qss = (
            'QPushButton { background: #1C232A; color: #CBD5E1; border: 1px solid #354249;'
            ' border-radius: 10px; padding: 6px 12px; font-weight: 600; }'
            'QPushButton:hover { background: #27323C; color: #FFFFFF; }'
            'QPushButton:checked { background: #2F7CF6; color: #FFFFFF; border-color: #4D92FF; }'
        )
        for btn in self.style_buttons.values():
            btn.setStyleSheet(pill_qss)
        for key, _label, swatch in _THEME_PILLS:
            btn = self.theme_buttons[key]
            btn.setStyleSheet(
                'QPushButton { background: #1C232A; color: #CBD5E1; border: 1px solid #354249;'
                ' border-radius: 10px; padding: 6px 12px; font-weight: 600; }'
                'QPushButton:hover { background: #27323C; color: #FFFFFF; }'
                f'QPushButton:checked {{ background: #2F7CF6; color: #FFFFFF; border-color: {swatch}; }}'
            )

    def _pick_style(self, style):
        self._selected_style = style
        self.appearance_preview.emit(self._selected_style, self._selected_theme)

    def _pick_theme(self, theme):
        self._selected_theme = theme
        self.appearance_preview.emit(self._selected_style, self._selected_theme)

    def _save(self):
        try:
            style_changed = self._selected_style != self.original.card_style
            self.value = replace(self.original, city=self.city.text(), country=self.country.text(),
                                 madhhab=self.madhhab.currentData(), method=self.method.currentData(),
                                 adjustments={key: spin.value() for key, spin in self.adjustments.items()},
                                 always_on_top=self.on_top.isChecked(),
                                 desktop_pinned=self.pin_desktop.isChecked(),
                                 card_style=self._selected_style,
                                 glass_theme=self._selected_theme,
                                 custom_size=[] if style_changed else list(self.original.custom_size)).validate()
            self.accept()
        except ValueError as exc:
            self.feedback.setText(str(exc))


class PrayerFetchThread(QThread):
    result = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, settings, cached, parent=None):
        super().__init__(parent)
        self.settings, self.cached = settings, cached

    def run(self):
        try:
            self.result.emit(fetch_schedule(self.settings, self.cached,
                                           cancelled=self.isInterruptionRequested))
        except Exception as exc:
            self.failed.emit(str(exc))


class PrayerWidget(QWidget):
    quit_requested = pyqtSignal()

    def __init__(self, store=None, start_network=True):
        super().__init__()
        self.store = store or PrayerStore()
        self.settings = self.store.settings()
        if sys.platform != 'win32':
            self.settings.desktop_pinned = False
        self.data = self.store.cache(self.settings)
        self._worker = None
        self._generation = 0
        self._closing = False
        self._on_shutdown = None
        self._drag = None
        self._resize_edges_active = ''
        self._resize_origin = None
        self._resize_start_geom = None
        self._animation = None
        self._error = ''
        self._error_detail = ''
        self._next_attempt = 0
        self._network = start_network
        self._desktop = DesktopPin(self)
        self._pin_suspended = False
        self._pin_retry = 0
        self._pin_error = ''
        self._progress_prayer = None
        self._active_prayer = 'Fajr'
        self._applied_theme_key = None
        self._update_flags()
        # Full 32-bit per-pixel RGBA antialiasing across floating and desktop-pinned
        # states (DesktopPin uses top-level ownership + HWND_BOTTOM, never WS_CHILD).
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setMouseTracking(True)
        self.setMinimumSize(1, 1)
        self.setWindowTitle('Annie · Намаз')
        build_card(self)
        self.pin_button.setVisible(sys.platform == 'win32')
        self.pin_button.setChecked(self.settings.desktop_pinned)
        self._set_size(False)
        self._place()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)
        self._timer.start(1000)
        self.tick()
        if start_network and self.settings.city:
            QTimer.singleShot(0, lambda: self.refresh(True))

    def _update_flags(self):
        self._desktop.detach()
        flags = Qt.Tool | Qt.FramelessWindowHint
        if self.settings.always_on_top and not self.settings.desktop_pinned:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def paintEvent(self, event):
        paint_glass(self)

    def nativeEvent(self, eventType, message):
        if (sys.platform == 'win32' and self.settings.desktop_pinned
                and self._desktop.attached and eventType == 'windows_generic_MSG'):
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == _WM_WINDOWPOSCHANGING and msg.lParam:
                    pos = _WINDOWPOS.from_address(msg.lParam)
                    if not (pos.flags & _SWP_NOZORDER):
                        pos.hwndInsertAfter = _HWND_BOTTOM
            except (AttributeError, TypeError, ValueError, OSError):
                pass
        return super().nativeEvent(eventType, message)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._apply_pin)

    def _apply_pin(self):
        if (self._closing or self._pin_suspended or not self.isVisible()
                or self.testAttribute(Qt.WA_DontShowOnScreen)):
            return
        if not self.settings.desktop_pinned:
            self._desktop.detach()
            return
        try:
            self._desktop.attach()
            self.update()
            self._pin_error = ''
        except Exception as exc:
            self._pin_error = str(exc)
        self._pin_retry = time.monotonic() + 10
        self.pin_button.setChecked(self._desktop.attached)
        self.pin_button.setToolTip('Открепить, чтобы переместить виджет' if self._desktop.attached
                                  else self._pin_error or 'Закрепить на рабочем столе')

    def set_pinned(self, pinned):
        self._drag = None
        self._resize_edges_active = ''
        self.unsetCursor()
        self._desktop.detach()
        self.settings.desktop_pinned = bool(pinned) and sys.platform == 'win32'
        if self.settings.desktop_pinned:
            self.settings.always_on_top = False
        self._pin_error = ''
        self._update_flags()
        self.show()
        self._apply_pin()
        self.pin_button.setChecked(self.settings.desktop_pinned and not self._pin_error)
        self._save_appearance()

    def _layout_finished(self):
        self._clamp()
        self._pin_suspended = False
        self._apply_pin()

    def _size_bounds(self):
        if self.settings.compact:
            return (220, 198, 420, 340)
        style = self.settings.card_style
        if style == 'ribbon':
            return (460, 144, 860, 220)
        if style == 'horizon':
            return (440, 272, 820, 420)
        if style == 'focus':
            return (440, 248, 820, 400)
        return (440, 236, 820, 400)

    def _preset_size(self):
        if self.settings.compact:
            return (250, 226)
        style = self.settings.card_style
        if style == 'focus':
            return (536, 266)
        if style == 'horizon':
            return (536, 296)
        if style == 'ribbon':
            return (560, 154)
        return (536, 268)

    def _set_size(self, animated=True, use_custom=True):
        compact = self.settings.compact
        style = self.settings.card_style
        is_focus = (not compact) and style == 'focus'
        is_horizon = (not compact) and style == 'horizon'
        is_ribbon = (not compact) and style == 'ribbon'

        self.times_panel.setVisible(not compact)
        self.hero_panel.setVisible(compact or is_focus)
        self.arc_widget.setVisible(is_horizon)
        if is_horizon:
            self.progress_bar.hide()
        show_summary = (not compact) and (not is_focus)
        self.summary_countdown.setVisible(show_summary)
        self.header_divider.setVisible(show_summary)
        self.summary_countdown.setProperty('pill', is_horizon)
        self.summary_countdown.style().unpolish(self.summary_countdown)
        self.summary_countdown.style().polish(self.summary_countdown)
        self.at_label.setVisible(compact or is_focus)
        self.method_label.setVisible(not compact)
        self.date_row.setStretch(0, 2 if compact else 1)
        self.date_row.setStretch(2, 1)
        self.footer_divider.setVisible(not is_ribbon)
        self.footer.setVisible(bool(self._error) or bool(self._worker) or bool(self._pin_error) or not self.data)

        # In Focus/Compact mode, place the progress bar neatly beneath the hero countdown.
        self.outer_layout.removeWidget(self.progress_bar)
        progress_idx = self.outer_layout.indexOf(self.hero_panel) + (1 if (compact or is_focus) else 0)
        self.outer_layout.insertWidget(progress_idx, self.progress_bar)

        if compact:
            self.outer_layout.setContentsMargins(20, 17, 20, 16)
            self.outer_layout.setSpacing(8)
        elif is_ribbon:
            self.outer_layout.setContentsMargins(22, 15, 22, 14)
            self.outer_layout.setSpacing(6)
            self.times_grid.setContentsMargins(0, 0, 0, 0)
            self.times_grid.setSpacing(6)
        elif is_focus:
            self.outer_layout.setContentsMargins(26, 19, 26, 17)
            self.outer_layout.setSpacing(9)
            self.times_grid.setContentsMargins(6, 6, 6, 6)
            self.times_grid.setSpacing(4)
        else:
            self.outer_layout.setContentsMargins(26, 21, 26, 19)
            self.outer_layout.setSpacing(10)
            self.times_grid.setContentsMargins(0, 6, 0, 4)
            self.times_grid.setSpacing(8)

        show_tile_icons = (not is_focus) and (not is_ribbon)
        for tile, _ in self.tiles.values():
            icon = tile.findChild(PrayerIcon)
            if icon:
                icon.setVisible(show_tile_icons)
            layout = tile.layout()
            if layout:
                if is_ribbon:
                    layout.setContentsMargins(4, 6, 4, 6)
                    layout.setSpacing(2)
                elif is_focus:
                    layout.setContentsMargins(4, 7, 4, 7)
                    layout.setSpacing(3)
                else:
                    layout.setContentsMargins(4, 12, 4, 12)
                    layout.setSpacing(5)

        width, height = self._preset_size()
        if use_custom and len(self.settings.custom_size) == 2:
            min_w, min_h, max_w, max_h = self._size_bounds()
            width = max(min_w, min(max_w, self.settings.custom_size[0]))
            height = max(min_h, min(max_h, self.settings.custom_size[1]))

        self._applied_theme_key = None
        apply_card_theme(self, self._active_prayer)

        # Geometry animation gives the same gentle expansion as a notification.
        target = self.geometry()
        target.setSize(QSize(width, height))
        if self._animation:
            self._animation.stop()
        if animated and self.isVisible():
            animation = QPropertyAnimation(self, b'geometry', self)
            animation.setDuration(230)
            animation.setEasingCurve(QEasingCurve.OutCubic)
            animation.setStartValue(self.geometry())
            animation.setEndValue(target)
            animation.finished.connect(self._layout_finished)
            self._animation = animation
            animation.start()
        else:
            self.resize(width, height)
            self._pin_suspended = False
        self.update()

    def _place(self):
        screen = QApplication.primaryScreen().availableGeometry()
        if self.settings.position:
            self.move(*self.settings.position)
        else:
            self.move(screen.right() - self.width() - 24, screen.top() + 60)
        self._clamp()

    def _clamp(self):
        if self._desktop.attached:
            return  # Native child coordinates belong to Explorer; never move via Qt.
        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left(), min(self.x(), area.right() - self.width() + 1))
        y = max(area.top(), min(self.y(), area.bottom() - self.height() + 1))
        self.move(x, y)

    def toggle_size(self):
        self._desktop.detach()
        self._pin_suspended = True
        self.settings.compact = not self.settings.compact
        self.settings.custom_size = []
        self._set_size(use_custom=False)
        self._save_appearance()

    def reset_size(self):
        self._desktop.detach()
        self._pin_suspended = True
        self.settings.custom_size = []
        self._set_size(use_custom=False)
        self._save_appearance()

    def set_card_style(self, style):
        if style not in CARD_STYLES:
            return
        self._desktop.detach()
        self._pin_suspended = True
        self.settings.card_style = style
        self.settings.compact = False
        self.settings.custom_size = []
        self._set_size(use_custom=False)
        self._save_appearance()

    def set_glass_theme(self, theme):
        if theme not in GLASS_THEMES:
            return
        self.settings.glass_theme = theme
        self._applied_theme_key = None
        self.tick()
        self.update()
        self._save_appearance()

    def _save_appearance(self):
        if not self._desktop.attached:
            self.settings.position = [self.x(), self.y()]
        if self.settings.city and self.settings.country:
            try:
                self.store.save_settings(self.settings)
            except OSError:
                self._error = 'Не удалось сохранить настройки'

    def _resize_edges(self, pos):
        if self.settings.desktop_pinned:
            return ''
        m = _RESIZE_MARGIN
        edges = ''
        if pos.x() <= m:
            edges += 'l'
        elif pos.x() >= self.width() - m:
            edges += 'r'
        if pos.y() <= m:
            edges += 't'
        elif pos.y() >= self.height() - m:
            edges += 'b'
        return edges

    def _update_hover_cursor(self, pos):
        if self.settings.desktop_pinned:
            self.unsetCursor()
            return
        edges = self._resize_edges(pos)
        if edges in ('lt', 'rb'):
            self.setCursor(Qt.SizeFDiagCursor)
        elif edges in ('rt', 'lb'):
            self.setCursor(Qt.SizeBDiagCursor)
        elif edges in ('l', 'r'):
            self.setCursor(Qt.SizeHorCursor)
        elif edges in ('t', 'b'):
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def event(self, ev):
        if ev.type() == QEvent.HoverMove and not self._resize_edges_active and self._drag is None:
            self._update_hover_cursor(ev.pos())
        elif ev.type() == QEvent.HoverLeave and not self._resize_edges_active:
            self.unsetCursor()
        return super().event(ev)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self.settings.desktop_pinned:
            edges = self._resize_edges(event.pos())
            if edges:
                if self._animation:
                    self._animation.stop()
                self._resize_edges_active = edges
                self._resize_origin = event.globalPos()
                self._resize_start_geom = QRect(self.geometry())
                event.accept()
                return
            self._drag = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.settings.desktop_pinned:
            return
        if self._resize_edges_active and (event.buttons() & Qt.LeftButton):
            delta = event.globalPos() - self._resize_origin
            geom = QRect(self._resize_start_geom)
            min_w, min_h, max_w, max_h = self._size_bounds()
            if 'r' in self._resize_edges_active:
                geom.setRight(geom.left() + max(min_w, min(max_w, geom.width() + delta.x())) - 1)
            if 'l' in self._resize_edges_active:
                new_w = max(min_w, min(max_w, geom.width() - delta.x()))
                geom.setLeft(geom.right() - new_w + 1)
            if 'b' in self._resize_edges_active:
                geom.setBottom(geom.top() + max(min_h, min(max_h, geom.height() + delta.y())) - 1)
            if 't' in self._resize_edges_active:
                new_h = max(min_h, min(max_h, geom.height() - delta.y()))
                geom.setTop(geom.bottom() - new_h + 1)
            self.setGeometry(geom)
            event.accept()
            return
        if self._drag is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPos() - self._drag)
            event.accept()
            return
        self._update_hover_cursor(event.pos())

    def mouseReleaseEvent(self, event):
        if self._resize_edges_active:
            self._resize_edges_active = ''
            self._resize_origin = None
            self._resize_start_geom = None
            self.settings.custom_size = [self.width(), self.height()]
            self._clamp()
            self._save_appearance()
            self._update_hover_cursor(event.pos())
            return
        if self._drag is not None:
            self._drag = None
            self._clamp()
            self._save_appearance()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction('Настройки…', self.open_settings)
        menu.addAction('Обновить расписание', lambda: self.refresh(True))
        menu.addAction('Изменить размер', self.toggle_size)
        if self.settings.custom_size:
            menu.addAction('Сбросить размер', self.reset_size)
        style_menu = menu.addMenu('Стиль карточки')
        for key, title in CARD_STYLES.items():
            action = style_menu.addAction(title)
            action.setCheckable(True)
            action.setChecked((not self.settings.compact) and self.settings.card_style == key)
            action.triggered.connect(lambda checked=False, s=key: self.set_card_style(s))
        theme_menu = menu.addMenu('Оттенок стекла')
        for key, title in GLASS_THEMES.items():
            action = theme_menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(self.settings.glass_theme == key)
            action.triggered.connect(lambda checked=False, t=key: self.set_glass_theme(t))
        if sys.platform == 'win32':
            pin = menu.addAction('Закрепить на рабочем столе')
            pin.setCheckable(True)
            pin.setChecked(self.settings.desktop_pinned)
            pin.triggered.connect(self.set_pinned)
        menu.addSeparator()
        menu.addAction('Скрыть виджет', self.hide)
        menu.addAction('Выйти', self.quit_requested.emit)
        menu.exec_(event.globalPos())

    def open_settings(self):
        from annie import prayer_startup
        prev_style = self.settings.card_style
        prev_theme = self.settings.glass_theme
        prev_compact = self.settings.compact
        prev_custom = list(self.settings.custom_size)
        dialog = PrayerSettingsDialog(self.settings, None if self._desktop.attached else self)

        def preview(style, theme):
            style_changed = style != self.settings.card_style
            self.settings.card_style = style
            self.settings.glass_theme = theme
            if style_changed:
                self.settings.compact = False
            self._applied_theme_key = None
            self._set_size(False, use_custom=not style_changed)
            self.tick()
            self.update()

        dialog.appearance_preview.connect(preview)
        if dialog.exec_() != QDialog.Accepted:
            self.settings.card_style = prev_style
            self.settings.glass_theme = prev_theme
            self.settings.compact = prev_compact
            self.settings.custom_size = prev_custom
            self._applied_theme_key = None
            self._set_size(False)
            self.tick()
            self.update()
            return
        try:
            self.store.save_settings(dialog.value)
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, 'Намаз', str(exc))
            return
        try:
            prayer_startup.set_enabled(dialog.autostart.isChecked())
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, 'Намаз', f'Настройки сохранены, но автозапуск не изменён: {exc}')
        self.settings = dialog.value
        self._generation += 1
        self.data = self.store.cache(self.settings)
        self._error = ''
        self._error_detail = ''
        self._next_attempt = 0
        self._update_flags()
        self.pin_button.setChecked(self.settings.desktop_pinned)
        self._set_size(False)
        self.show()
        self.tick()
        self.refresh(True)

    def refresh(self, force=False):
        if (self._closing or self._worker is not None or not self._network
                or not self.settings.city or not self.settings.country):
            return
        if not force and (not refresh_due(self.data) or time.monotonic() < self._next_attempt):
            return
        self._next_attempt = time.monotonic() + 600
        generation = self._generation
        worker = PrayerFetchThread(replace(self.settings, adjustments=dict(self.settings.adjustments)), self.data, self)
        self._worker = worker

        def result(data):
            if self._closing or generation != self._generation:
                return
            self.data = data
            self._error = ''
            self._error_detail = ''
            try:
                self.store.save_cache(data)
            except OSError:
                self._error = 'Время получено, но кэш не сохранён'
                self._error_detail = 'Новые времена получены, но локальный кэш не сохранён.'
            self.tick()

        def failed(message):
            if not self._closing and generation == self._generation:
                self._error = 'Обновление не удалось'
                self._error_detail = message
                self.tick()

        def finished():
            self._worker = None
            worker.deleteLater()
            if self._closing:
                if self._on_shutdown:
                    self._on_shutdown()
            elif generation != self._generation:
                self.refresh(True)
            else:
                self.tick()

        worker.result.connect(result)
        worker.failed.connect(failed)
        worker.finished.connect(finished)
        worker.start()

    def tick(self, now=None):
        now = now or datetime.now(timezone.utc)
        current = today_schedule(self.data, now)
        upcoming = next_prayer(self.data, now)
        city = self.settings.city.split(',', 1)[0].strip()
        self.location.setText(_CITY_NAMES.get(city.casefold(), city[:24]))
        self.location.setToolTip(f'{self.settings.city}, {self.settings.country}')
        hijri = _display_hijri(current.get('hijri', '')) if current else ''
        self.hijri_label.setText(('☾  ' + hijri) if hijri else '')
        if (self.settings.desktop_pinned and time.monotonic() >= self._pin_retry
                and not self._desktop.attached):
            self._apply_pin()
        tomorrow = False
        active_prayer = None
        light = is_light_glass(self.settings.glass_theme)
        if upcoming:
            when, name = upcoming
            active_prayer = name
            seconds = max(0, int(when.timestamp() - now.timestamp()))
            hours, remainder = divmod(seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            genitive = {'Fajr': 'Фаджра', 'Dhuhr': 'Зухра', 'Asr': 'Асра', 'Maghrib': 'Магриба', 'Isha': 'Иша'}
            local = local_now(self.data, now)
            tomorrow = when.astimezone(local.tzinfo).date() > local.date()
            suffix = ' · завтра' if (tomorrow and not self.settings.compact) else ''
            self.next_label.setText(f'До {genitive[name]}' + suffix)
            self.at_label.setText(('Завтра в ' if tomorrow else 'Сегодня в ') + when.strftime('%H:%M'))
            self.countdown.setText(f'{hours:02}:{minutes:02}:{seconds:02}')
            self.hero_icon.set_prayer(name)
            self.hero_icon.set_state(True, False, light)
        else:
            self.next_label.setText('Нужно обновление' if self.settings.city else 'Выбрать город')
            self.at_label.setText('Нет актуального расписания')
            self.countdown.setText('—:—:—')
            self.hero_icon.set_state(False, True, light)
        self.summary_countdown.setText(self.countdown.text())

        theme_prayer = active_prayer or 'Fajr'
        theme_key = (self.settings.glass_theme, self.settings.card_style, theme_prayer)
        if self._applied_theme_key != theme_key:
            self._active_prayer = theme_prayer
            apply_card_theme(self, theme_prayer)
            self._applied_theme_key = theme_key
            self.update()
        if not upcoming:
            self.next_dot.set_color('#94A3B8')
        else:
            self.next_dot.set_color(PRAYER_ACCENTS[active_prayer])

        progress = _prayer_interval_progress(self.data, current, upcoming, now)
        self.arc_widget.set_state(theme_prayer, progress, light)
        hide_bar_for_horizon = (not self.settings.compact) and self.settings.card_style == 'horizon'
        if progress is None or hide_bar_for_horizon:
            self.progress_bar.hide()
        else:
            self._progress_prayer = active_prayer
            self.progress_bar.setValue(progress)
            self.progress_bar.show()
        for name, (tile, label) in self.tiles.items():
            active = bool(upcoming and upcoming[1] == name and current)
            scheduled = datetime.fromisoformat(current['times'][name]) if current else None
            shown_time = upcoming[0] if active and tomorrow else scheduled
            label.setText(shown_time.strftime('%H:%M') if shown_time else '—:—')
            past = bool((not tomorrow) and shown_time and shown_time <= now and not active)
            if tile.property('next') != active or tile.property('past') != past:
                tile.setProperty('next', active)
                tile.setProperty('past', past)
                tile.style().unpolish(tile)
                tile.style().polish(tile)
                tile.update()
                for child in tile.findChildren(QLabel):
                    child.setProperty('next', active)
                    child.setProperty('past', past)
                    child.style().unpolish(child)
                    child.style().polish(child)
            icon = tile.findChild(PrayerIcon)
            icon.set_state(active, past, light)
        if current:
            method = METHODS[self.settings.method].split(' · ')[0]
            self.method_label.setText(f'{MADHHABS[self.settings.madhhab]} · {method}')
            details = f'{MADHHABS[self.settings.madhhab]} · {METHODS[self.settings.method]} · AlAdhan'
            if any(self.settings.adjustments.values()):
                details += ' · с поправками'
            self.method_label.setToolTip(
                f'{details}\n{current["date"]} · {self.data["timezone"]}\n'
                'Расчётный источник; сверяйте время с местной мечетью.')
            self.footer.setToolTip(self.method_label.toolTip())
            footer = 'Расчётное расписание · Сверяйте время с местной мечетью'
        else:
            self.method_label.clear()
            self.method_label.setToolTip('')
            self.footer.setToolTip('')
            footer = 'Укажите город и страну в настройках' if not self.settings.city else 'Нет данных на сегодня'
        if self._error:
            footer = (self._error + ' · показаны сохранённые данные'
                      if current and self._error == 'Обновление не удалось' else self._error)
            if self._error_detail:
                self.footer.setToolTip(self._error_detail)
        elif self._worker:
            footer = 'Обновление расписания…' if current else 'Загрузка расписания…'
        if self._pin_error:
            footer += ' · не закреплён'
            self.pin_button.setToolTip(self._pin_error)
        self.footer.setText(footer)
        show_status = bool(self._error) or bool(self._worker) or bool(self._pin_error) or not current
        self.footer.setVisible(show_status)
        if self._network:
            self.refresh()

    def shutdown(self, callback):
        self._closing = True
        self._timer.stop()
        self._on_shutdown = callback
        self._save_appearance()
        self._desktop.detach()
        self.hide()
        if self._worker:
            self._worker.requestInterruption()
        else:
            callback()

    def closeEvent(self, event):
        event.ignore()
        self.quit_requested.emit()
