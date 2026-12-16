"""Resolution-independent glass card and prayer symbols, drawn natively by Qt."""
from PyQt5.QtCore import Qt, QRectF, QPointF
from PyQt5.QtGui import (QColor, QPainter, QPainterPath, QLinearGradient,
                         QRadialGradient, QPen)
from PyQt5.QtWidgets import (QWidget, QPushButton, QLabel, QFrame, QVBoxLayout,
                             QHBoxLayout, QSizePolicy, QProgressBar)

from annie.gui.design import UI_FONT, MONO_FONT
from annie.prayer_times import DISPLAY_TIMES, NAMES

PRAYER_ACCENTS = {
    'Fajr': '#A78BFA',
    'Sunrise': '#38BDF8',
    'Dhuhr': '#FBBF24',
    'Asr': '#FB923C',
    'Maghrib': '#FB7185',
    'Isha': '#818CF8',
}


class PrayerIcon(QWidget):
    def __init__(self, prayer='Fajr', parent=None):
        super().__init__(parent)
        self.prayer = prayer
        self._active = False
        self._dimmed = False
        self.setFixedSize(38, 38)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAccessibleName(NAMES.get(prayer, prayer))

    def set_prayer(self, prayer):
        if self.prayer != prayer:
            self.prayer = prayer
            self.setAccessibleName(NAMES.get(prayer, prayer))
            self.update()

    def set_state(self, active=False, dimmed=False):
        state = (bool(active), bool(dimmed))
        if state != (self._active, self._dimmed):
            self._active, self._dimmed = state
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / 40, self.height() / 40)
        color = QColor(PRAYER_ACCENTS.get(self.prayer, '#DCE7F5')
                       if self._active else '#DCE7F5')
        if self._dimmed:
            color = QColor('#A6B4C7')
            p.setOpacity(.45)
        if self._active:
            tint = QColor(color)
            tint.setAlpha(34)
            p.setPen(Qt.NoPen)
            p.setBrush(tint)
            p.drawEllipse(QRectF(2, 2, 36, 36))
        p.setPen(QPen(color, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.prayer in ('Fajr', 'Isha'):
            moon = QPainterPath()
            moon.addEllipse(QRectF(12, 8, 18, 22))
            cut = QPainterPath()
            cut.addEllipse(QRectF(7, 4, 18, 22))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawPath(moon.subtracted(cut))
            p.setPen(QPen(color, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if self.prayer == 'Isha':
                p.drawPoint(QPointF(28, 10))
                p.drawPoint(QPointF(32, 16))
            else:
                p.drawLine(QPointF(20, 29), QPointF(20, 33))
                p.drawLine(QPointF(16, 33), QPointF(24, 33))
        elif self.prayer in ('Sunrise', 'Maghrib'):
            p.save()
            if self.prayer == 'Sunrise':
                p.setClipRect(QRectF(5, 5, 30, 18))
            else:
                p.setClipRect(QRectF(5, 23, 30, 13))
            p.drawEllipse(QRectF(13, 14, 14, 14))
            p.restore()
            p.drawLine(QPointF(7, 23), QPointF(33, 23))
            p.drawLine(QPointF(20, 5), QPointF(20, 9))
            p.drawLine(QPointF(9, 12), QPointF(12, 15))
            p.drawLine(QPointF(31, 12), QPointF(28, 15))
        else:
            center = QPointF(20, 20 if self.prayer == 'Dhuhr' else 24)
            p.drawEllipse(center, 5, 5)
            p.save()
            p.translate(center)
            for _ in range(8):
                p.drawLine(QPointF(0, -8), QPointF(0, -11))
                p.rotate(45)
            p.restore()
            if self.prayer == 'Asr':
                p.drawLine(QPointF(9, 33), QPointF(31, 33))


class CardButton(QPushButton):
    def __init__(self, glyph, tooltip, parent=None):
        super().__init__('', parent)
        self.glyph = glyph
        self.setFixedSize(30, 30)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#F0F6FF'), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.glyph == 'pin':
            path = QPainterPath(QPointF(10, 6))
            path.lineTo(17, 6)
            path.lineTo(16, 13)
            path.lineTo(19, 16)
            path.lineTo(8, 16)
            path.lineTo(11, 13)
            path.closeSubpath()
            if self.isChecked():
                p.setBrush(QColor(230, 244, 255, 180))
            p.drawPath(path)
            p.drawLine(QPointF(13.5, 16), QPointF(13.5, 22))
        elif self.glyph == 'size':
            p.drawLine(7, 17, 17, 7)
            p.drawLine(12, 7, 17, 7)
            p.drawLine(17, 7, 17, 12)
            p.drawLine(7, 12, 7, 17)
            p.drawLine(7, 17, 12, 17)
        else:
            p.drawEllipse(QRectF(8, 8, 11, 11))
            p.drawEllipse(QRectF(11, 11, 5, 5))
            p.translate(13.5, 13.5)
            for _ in range(8):
                p.drawLine(QPointF(0, -6), QPointF(0, -8))
                p.rotate(45)


def paint_glass(widget):
    p = QPainter(widget)
    p.setRenderHint(QPainter.Antialiasing)
    rect = QRectF(widget.rect()).adjusted(3, 2, -3, -5)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(10, 25, 48, 38))
    p.drawRoundedRect(rect.translated(0, 3), 26, 26)
    background = QLinearGradient(rect.topLeft(), rect.bottomRight())
    background.setColorAt(0, QColor(92, 137, 197, 235))
    background.setColorAt(.55, QColor(78, 111, 153, 235))
    background.setColorAt(1, QColor(105, 142, 151, 235))
    p.setBrush(background)
    border = QLinearGradient(rect.topLeft(), rect.bottomRight())
    border.setColorAt(0, QColor(236, 248, 255, 185))
    border.setColorAt(.55, QColor(236, 248, 255, 35))
    border.setColorAt(1, QColor(236, 248, 255, 115))
    p.setPen(QPen(border, 1.1))
    p.drawRoundedRect(rect, 26, 26)
    glow = QRadialGradient(QPointF(rect.left() + rect.width() * .2, rect.top()), rect.width() * .85)
    glow.setColorAt(0, QColor(225, 240, 255, 34))
    glow.setColorAt(1, QColor(225, 240, 255, 0))
    p.save()
    shape = QPainterPath()
    shape.addRoundedRect(rect, 26, 26)
    p.setClipPath(shape)
    p.setPen(Qt.NoPen)
    p.setBrush(glow)
    p.drawRect(rect)
    p.restore()


def build_card(w):
    w.setObjectName('prayerCard')
    w.setStyleSheet(f'''
        QWidget#prayerCard {{ font-family: '{UI_FONT}'; color: #F2F7FF; }}
        QLabel {{ background: transparent; border: none; color: #F2F7FF; }}
        QPushButton {{ background: transparent; border: none; border-radius: 9px; padding: 0; }}
        QPushButton:hover {{ background: rgba(255,255,255,28); }}
        QPushButton:checked {{ background: rgba(230,246,255,42); }}
        QPushButton:focus {{ border: 1px solid rgba(230,246,255,150); }}
        QFrame#nextPrayerDot {{ background: #A78BFA; border: none; border-radius: 4px; }}
        QFrame#headerDivider {{ background: rgba(255,255,255,72); border: none; }}
        QProgressBar#prayerProgress {{ background: rgba(255,255,255,36); border: none; border-radius: 3px; }}
        QProgressBar#prayerProgress::chunk {{ background: #A78BFA; border-radius: 3px; }}
        QFrame#timeTile {{ background: transparent; border: 1px solid transparent; border-radius: 14px; }}
        QFrame#timeTile[next="true"] {{ background: rgba(234,245,255,38); border: 1px solid rgba(245,250,255,135); }}
        QFrame#timeTile[past="true"] QLabel#prayerName {{ color: rgba(220,232,245,150); }}
        QFrame#timeTile[past="true"] QLabel#prayerTime {{ color: rgba(220,232,245,185); }}
        QFrame#timeTile[next="true"] QLabel#prayerName {{ color: #FFFFFF; }}
        QFrame#timeTile[next="true"] QLabel#prayerTime {{ color: #FFFFFF; font-weight: 700; }}
        QLabel#prayerName {{ font-size: 12px; color: #DBE7F4; }}
        QLabel#prayerTime {{ font-size: 17px; font-weight: 650; }}
    ''')
    outer = QVBoxLayout(w)
    outer.setContentsMargins(20, 15, 20, 14)
    outer.setSpacing(6)
    top = QHBoxLayout()
    top.setSpacing(6)
    w.next_dot = QFrame()
    w.next_dot.setObjectName('nextPrayerDot')
    w.next_dot.setFixedSize(8, 8)
    top.addWidget(w.next_dot)
    w.next_label = QLabel('Выбрать город')
    w.next_label.setStyleSheet('font-size: 16px; font-weight: 600;')
    w.next_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    top.addWidget(w.next_label, 1)
    w.summary_countdown = QLabel('—:—:—')
    w.summary_countdown.setStyleSheet(f"font-family: '{MONO_FONT}'; font-size: 19px; font-weight: 650;")
    top.addWidget(w.summary_countdown)
    divider = QFrame()
    divider.setObjectName('headerDivider')
    divider.setFixedSize(1, 16)
    top.addWidget(divider)
    w.size_button = CardButton('size', 'Компактный / широкий виджет')
    w.size_button.clicked.connect(w.toggle_size)
    top.addWidget(w.size_button)
    w.pin_button = CardButton('pin', 'Закрепить на рабочем столе')
    w.pin_button.setCheckable(True)
    w.pin_button.clicked.connect(w.set_pinned)
    top.addWidget(w.pin_button)
    w.settings_button = CardButton('settings', 'Город, мазхаб и метод расчёта')
    w.settings_button.clicked.connect(w.open_settings)
    top.addWidget(w.settings_button)
    outer.addLayout(top)
    w.progress_bar = QProgressBar()
    w.progress_bar.setObjectName('prayerProgress')
    w.progress_bar.setRange(0, 1000)
    w.progress_bar.setTextVisible(False)
    w.progress_bar.setFixedHeight(5)
    w.progress_bar.setAccessibleName('Ход времени до следующего намаза')
    w.progress_bar.setToolTip('Прогресс интервала от предыдущего намаза')
    w.progress_bar.hide()
    outer.addWidget(w.progress_bar)
    w.hero_panel = QWidget()
    hero = QHBoxLayout(w.hero_panel)
    hero.setContentsMargins(0, 4, 0, 0)
    hero.setSpacing(6)
    w.hero_icon = PrayerIcon('Asr')
    hero.addWidget(w.hero_icon)
    w.countdown = QLabel('—:—:—')
    w.countdown.setStyleSheet(f"font-family: '{MONO_FONT}'; font-size: 30px; font-weight: 600;")
    hero.addWidget(w.countdown)
    outer.addWidget(w.hero_panel)
    w.at_label = QLabel('')
    w.at_label.setStyleSheet('font-size: 11px; color: #D3E1EF;')
    outer.addWidget(w.at_label)
    w.times_panel = QWidget()
    grid = QHBoxLayout(w.times_panel)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(4)
    w.tiles = {}
    for name in DISPLAY_TIMES:
        tile = QFrame()
        tile.setObjectName('timeTile')
        column = QVBoxLayout(tile)
        column.setContentsMargins(2, 5, 2, 6)
        column.setSpacing(3)
        icon = PrayerIcon(name)
        column.addWidget(icon, 0, Qt.AlignHCenter)
        title = QLabel(NAMES[name])
        title.setObjectName('prayerName')
        title.setAlignment(Qt.AlignCenter)
        value = QLabel('—:—')
        value.setObjectName('prayerTime')
        value.setAlignment(Qt.AlignCenter)
        column.addWidget(title)
        column.addWidget(value)
        grid.addWidget(tile, 1)
        w.tiles[name] = tile, value
    outer.addWidget(w.times_panel)
    w.date_row = QHBoxLayout()
    w.hijri_label = QLabel('')
    w.hijri_label.setStyleSheet('font-size: 11px; color: #D5E2EF;')
    w.hijri_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    w.date_row.addWidget(w.hijri_label, 1)
    w.method_label = QLabel('')
    w.method_label.setStyleSheet('font-size: 10px; color: #D5E2EF;')
    w.date_row.addWidget(w.method_label, 0, Qt.AlignCenter)
    w.location = QLabel('')
    w.location.setStyleSheet('font-size: 11px; font-weight: 600; color: #F2F7FF;')
    w.date_row.addWidget(w.location)
    outer.addLayout(w.date_row)
    w.footer = QLabel('Выберите город в настройках')
    w.footer.setWordWrap(True)
    w.footer.setStyleSheet('font-size: 10px; color: #D7E4F1;')
    outer.addWidget(w.footer)
