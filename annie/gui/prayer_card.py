"""Resolution-independent refined glass card matching the HTML showcase pixel-for-pixel."""
import sys

from PyQt5.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt5.QtGui import (QColor, QPainter, QPainterPath, QLinearGradient,
                         QRadialGradient, QPen)
from PyQt5.QtWidgets import (QWidget, QPushButton, QLabel, QFrame, QVBoxLayout,
                             QHBoxLayout, QSizePolicy, QProgressBar)

from annie.gui.design import UI_FONT
from annie.prayer_times import DISPLAY_TIMES, NAMES

PRAYER_ACCENTS = {
    'Fajr': '#A78BFA',
    'Sunrise': '#38BDF8',
    'Dhuhr': '#FBBF24',
    'Asr': '#FB923C',
    'Maghrib': '#FB7185',
    'Isha': '#818CF8',
}

PRAYER_ACCENTS_BRIGHT = {
    'Fajr': '#C4B5FD',
    'Sunrise': '#7DD3FC',
    'Dhuhr': '#FDE047',
    'Asr': '#FDBA74',
    'Maghrib': '#FDA4AF',
    'Isha': '#A5B4FC',
}

PRAYER_ACCENTS_LIGHT = {
    'Fajr': '#6D28D9',
    'Sunrise': '#0369A1',
    'Dhuhr': '#B45309',
    'Asr': '#C2410C',
    'Maghrib': '#BE123C',
    'Isha': '#4338CA',
}

# Exact composite color simulation of .wp-* wallpaper + .glass-dark / .glass-light from the HTML.
_GLASS_PALETTES = {
    'midnight': {
        'light': False,
        'bg_stops': ((31, 30, 74), (24, 39, 78), (15, 45, 76)),
        'tl_glow': (99, 102, 241, 95),
        'tc_glow': (139, 92, 246, 52),
        'br_glow': (14, 165, 233, 78),
        'glass_top': (255, 255, 255, 22),
        'glass_bot': (255, 255, 255, 6),
        'border': (255, 255, 255, 56),
        'inner_top': (255, 255, 255, 68),
    },
    'aurora': {
        'light': False,
        'bg_stops': ((20, 44, 62), (24, 58, 76), (20, 46, 68)),
        'tl_glow': (16, 185, 129, 76),
        'tc_glow': (129, 140, 248, 66),
        'br_glow': (56, 189, 248, 84),
        'glass_top': (255, 255, 255, 32),
        'glass_bot': (255, 255, 255, 10),
        'border': (255, 255, 255, 56),
        'inner_top': (255, 255, 255, 72),
    },
    'dusk': {
        'light': False,
        'bg_stops': ((52, 34, 78), (58, 38, 78), (38, 38, 74)),
        'tl_glow': (99, 102, 241, 82),
        'tc_glow': (244, 114, 182, 74),
        'br_glow': (251, 146, 60, 80),
        'glass_top': (255, 255, 255, 32),
        'glass_bot': (255, 255, 255, 10),
        'border': (255, 255, 255, 56),
        'inner_top': (255, 255, 255, 72),
    },
    'frost': {
        'light': True,
        'bg_stops': ((226, 237, 252), (231, 237, 252), (241, 245, 249)),
        'tl_glow': (56, 189, 248, 48),
        'tc_glow': (244, 114, 182, 24),
        'br_glow': (129, 140, 248, 46),
        'glass_top': (255, 255, 255, 165),
        'glass_bot': (255, 255, 255, 95),
        'border': (255, 255, 255, 225),
        'inner_top': (255, 255, 255, 245),
    },
}


def is_light_glass(theme_name):
    return bool(_GLASS_PALETTES.get(theme_name, _GLASS_PALETTES['midnight'])['light'])


def _rgba(hex_color, alpha):
    c = QColor(hex_color)
    return f'rgba({c.red()},{c.green()},{c.blue()},{alpha})'


class GlowingDot(QFrame):
    """10px pulsing-style status dot with soft radial outer glow matching HTML box-shadow."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('nextPrayerDot')
        self._color = QColor('#A78BFA')
        self.setFixedSize(18, 18)

    def set_color(self, hex_color):
        c = QColor(hex_color)
        if c != self._color:
            self._color = c
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        glow = QRadialGradient(center, 9.0)
        glow.setColorAt(0.0, QColor(self._color.red(), self._color.green(), self._color.blue(), 175))
        glow.setColorAt(0.55, QColor(self._color.red(), self._color.green(), self._color.blue(), 65))
        glow.setColorAt(1.0, QColor(self._color.red(), self._color.green(), self._color.blue(), 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(center, 9.0, 9.0)
        p.setBrush(self._color)
        p.drawEllipse(center, 4.8, 4.8)


class GlowProgressBar(QProgressBar):
    """6px rounded frosted progress track with a genuine soft outer glow matching HTML."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._accent = '#A78BFA'
        self._light_glass = False
        self.setRange(0, 1000)
        self.setTextVisible(False)
        self.setFixedHeight(14)

    def set_theme(self, accent_hex, light_glass=False):
        state = (accent_hex, bool(light_glass))
        if state != (self._accent, self._light_glass):
            self._accent, self._light_glass = state
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bar_h = 6.0
        y = (self.height() - bar_h) / 2.0
        rect = QRectF(0.0, y, float(self.width()), bar_h)
        radius = bar_h / 2.0

        track_color = QColor(15, 23, 42, 26) if self._light_glass else QColor(255, 255, 255, 30)
        p.setPen(Qt.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(rect, radius, radius)

        span = max(1, self.maximum() - self.minimum())
        frac = max(0.0, min(1.0, (self.value() - self.minimum()) / span))
        if frac <= 0.0:
            return

        fill_w = max(bar_h, rect.width() * frac)
        fill_rect = QRectF(rect.left(), rect.top(), min(rect.width(), fill_w), bar_h)
        accent = QColor(self._accent)

        # Soft outer glow around the filled bar (matches CSS box-shadow: 0 0 10px accent)
        glow_rect = fill_rect.adjusted(-1.0, -3.0, 2.0, 3.0)
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 52 if not self._light_glass else 38))
        p.drawRoundedRect(glow_rect, glow_rect.height() / 2.0, glow_rect.height() / 2.0)

        grad = QLinearGradient(fill_rect.topLeft(), fill_rect.topRight())
        grad.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 145))
        grad.setColorAt(1.0, accent)
        p.setBrush(grad)
        p.drawRoundedRect(fill_rect, radius, radius)


class PrayerTile(QFrame):
    """Open transparent slot when idle; frosted glowing tinted glass pill ONLY when active."""
    def __init__(self, prayer='Fajr', parent=None):
        super().__init__(parent)
        self.prayer = prayer
        self._accent = PRAYER_ACCENTS.get(prayer, '#A78BFA')
        self._accent_bright = PRAYER_ACCENTS_BRIGHT.get(prayer, '#C4B5FD')
        self._light_glass = False
        self._dock_mode = False
        self.setObjectName('timeTile')

    def set_visual_mode(self, light_glass=False, dock_mode=False):
        state = (bool(light_glass), bool(dock_mode))
        if state != (self._light_glass, self._dock_mode):
            self._light_glass, self._dock_mode = state
            self.update()

    def paintEvent(self, event):
        if not bool(self.property('next')):
            return  # Exact match to HTML: inactive prayers float cleanly on open glass with NO box!
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        radius = 12.0 if self._dock_mode else 16.0
        accent = QColor(self._accent)
        bright = QColor(self._accent_bright)

        # Match HTML: background: rgba(accent, 0.24); border: 1px solid rgba(accent_bright, 0.55)
        if self._light_glass:
            fill = QColor(accent.red(), accent.green(), accent.blue(), 60)
            border = QColor(PRAYER_ACCENTS_LIGHT.get(self.prayer, '#6D28D9'))
            border.setAlpha(135)
        else:
            fill = QColor(accent.red(), accent.green(), accent.blue(), 62)
            border = QColor(bright.red(), bright.green(), bright.blue(), 142)

        p.setPen(QPen(border, 1.1))
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)


class ClickablePill(QLabel):
    """Clean centered text that reveals a subtle frosted pill only on hover, matching HTML."""
    clicked = pyqtSignal()

    def __init__(self, text='', parent=None):
        super().__init__(text, parent)
        self._light_glass = False
        self._hovered = False
        self.setCursor(Qt.PointingHandCursor)

    def set_light_glass(self, light):
        light = bool(light)
        if self._light_glass != light:
            self._light_glass = light
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        if self.text() and self._hovered:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            r = rect.height() / 2.0
            bg = QColor(15, 23, 42, 22) if self._light_glass else QColor(255, 255, 255, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(rect, r, r)
            p.end()
        super().paintEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class PrayerIcon(QWidget):
    """Delicate 20px celestial icon centered inside a 36px slot (frosted halo only when active)."""
    def __init__(self, prayer='Fajr', parent=None):
        super().__init__(parent)
        self.prayer = prayer
        self._active = False
        self._dimmed = False
        self._light_glass = False
        self.setFixedSize(36, 36)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAccessibleName(NAMES.get(prayer, prayer))

    def set_prayer(self, prayer):
        if self.prayer != prayer:
            self.prayer = prayer
            self.setAccessibleName(NAMES.get(prayer, prayer))
            self.update()

    def set_state(self, active=False, dimmed=False, light_glass=None):
        light = self._light_glass if light_glass is None else bool(light_glass)
        state = (bool(active), bool(dimmed), light)
        if state != (self._active, self._dimmed, self._light_glass):
            self._active, self._dimmed, self._light_glass = state
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        accent_map = PRAYER_ACCENTS_LIGHT if self._light_glass else PRAYER_ACCENTS
        idle_hex = '#475569' if self._light_glass else '#D8E3F2'
        color = QColor(accent_map.get(self.prayer, idle_hex) if self._active else idle_hex)

        if self._dimmed:
            p.setOpacity(0.50)

        # Match HTML: w-9 h-9 rounded-full rgba(255,255,255,0.12) ONLY when active
        if self._active:
            circle_fill = QColor(255, 255, 255, 190) if self._light_glass else QColor(255, 255, 255, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(circle_fill)
            p.drawEllipse(QRectF(0.5, 0.5, w - 1.0, h - 1.0))

        # Draw exact 20x20 icon centered inside the 36x36 widget (matches HTML w-5 h-5 inside w-9 h-9)
        icon_size = min(w, h) * (20.0 / 36.0)
        offset_x = (w - icon_size) / 2.0
        offset_y = (h - icon_size) / 2.0
        p.translate(offset_x, offset_y)
        p.scale(icon_size / 24.0, icon_size / 24.0)

        fill_tint = QColor(color)
        fill_tint.setAlpha(58 if self._active else 44)
        stroke = QPen(color, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        if self.prayer == 'Fajr':
            moon = QPainterPath()
            moon.addEllipse(QRectF(5.5, 5.5, 13.0, 13.0))
            cut = QPainterPath()
            cut.addEllipse(QRectF(9.5, 3.5, 11.5, 11.5))
            p.setPen(stroke)
            p.setBrush(fill_tint)
            p.drawPath(moon.subtracted(cut))
            p.setPen(QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(16.5, 5.0), QPointF(16.5, 7.6))
            p.drawLine(QPointF(15.2, 6.3), QPointF(17.8, 6.3))
        elif self.prayer == 'Isha':
            moon = QPainterPath()
            moon.addEllipse(QRectF(5.5, 6.0, 13.0, 13.0))
            cut = QPainterPath()
            cut.addEllipse(QRectF(9.5, 4.0, 11.5, 11.5))
            p.setPen(stroke)
            p.setBrush(fill_tint)
            p.drawPath(moon.subtracted(cut))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(17.0, 6.5), 1.0, 1.0)
            p.drawEllipse(QPointF(20.0, 10.0), 0.8, 0.8)
        elif self.prayer == 'Sunrise':
            p.save()
            p.setClipRect(QRectF(3.0, 4.0, 18.0, 12.0))
            p.setPen(stroke)
            p.setBrush(fill_tint)
            p.drawEllipse(QRectF(7.0, 11.0, 10.0, 10.0))
            p.restore()
            p.setPen(stroke)
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(3.0, 16.0), QPointF(21.0, 16.0))
            p.drawLine(QPointF(6.0, 19.5), QPointF(18.0, 19.5))
            p.drawLine(QPointF(12.0, 4.0), QPointF(12.0, 7.0))
            p.drawLine(QPointF(5.6, 8.6), QPointF(7.6, 10.6))
            p.drawLine(QPointF(18.4, 8.6), QPointF(16.4, 10.6))
        elif self.prayer == 'Maghrib':
            p.save()
            p.setClipRect(QRectF(3.0, 4.0, 18.0, 11.5))
            p.setPen(stroke)
            p.setBrush(fill_tint)
            p.drawEllipse(QRectF(7.0, 10.5, 10.0, 10.0))
            p.restore()
            p.setPen(stroke)
            p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(3.0, 15.5), QPointF(21.0, 15.5))
            p.drawLine(QPointF(6.5, 19.0), QPointF(17.5, 19.0))
            p.drawLine(QPointF(12.0, 5.5), QPointF(12.0, 9.0))
            p.drawLine(QPointF(10.0, 7.5), QPointF(12.0, 9.3))
            p.drawLine(QPointF(14.0, 7.5), QPointF(12.0, 9.3))
        elif self.prayer == 'Dhuhr':
            p.setPen(stroke)
            p.setBrush(fill_tint)
            p.drawEllipse(QPointF(12.0, 12.0), 4.2, 4.2)
            p.save()
            p.translate(12.0, 12.0)
            p.setPen(QPen(color, 1.7, Qt.SolidLine, Qt.RoundCap))
            for _ in range(8):
                p.drawLine(QPointF(0.0, -7.3), QPointF(0.0, -9.5))
                p.rotate(45)
            p.restore()
        else:
            # Asr
            p.setPen(stroke)
            p.setBrush(fill_tint)
            p.drawEllipse(QPointF(12.0, 13.0), 4.0, 4.0)
            p.setPen(stroke)
            p.drawLine(QPointF(12.0, 5.0), QPointF(12.0, 7.0))
            p.drawLine(QPointF(5.5, 9.5), QPointF(7.0, 10.7))
            p.drawLine(QPointF(18.5, 9.5), QPointF(17.0, 10.7))
            p.drawLine(QPointF(4.0, 17.5), QPointF(20.0, 17.5))


class CelestialArc(QWidget):
    """Subtle luminous sky arc spanning all 6 prayers with a live current-moment indicator."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._active_prayer = 'Fajr'
        self._progress = None
        self._light_glass = False
        self.setFixedHeight(52)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_state(self, active_prayer, progress, light_glass=False):
        state = (active_prayer, progress, bool(light_glass))
        if state != (self._active_prayer, self._progress, self._light_glass):
            self._active_prayer, self._progress, self._light_glass = state
            self.update()

    def _point_on_arc(self, t, left, right, base_y, ctrl_y):
        mid_x = (left + right) * 0.5
        omt = 1.0 - t
        x = omt * omt * left + 2 * omt * t * mid_x + t * t * right
        y = omt * omt * base_y + 2 * omt * t * ctrl_y + t * t * base_y
        return QPointF(x, y)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        if w < 60:
            return
        left, right = 18.0, w - 18.0
        base_y = h - 8.0
        ctrl_y = -14.0

        curve = QPainterPath(QPointF(left, base_y))
        curve.quadTo(QPointF((left + right) * 0.5, ctrl_y), QPointF(right, base_y))

        guide_color = QColor(15, 23, 42, 36) if self._light_glass else QColor(255, 255, 255, 46)
        dash_pen = QPen(guide_color, 1.8, Qt.DashLine, Qt.RoundCap)
        dash_pen.setDashPattern([3, 4])
        p.setPen(dash_pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(curve)

        arc_grad = QLinearGradient(left, base_y, right, base_y)
        arc_grad.setColorAt(0.00, QColor('#A78BFA'))
        arc_grad.setColorAt(0.35, QColor('#38BDF8'))
        arc_grad.setColorAt(0.55, QColor('#FBBF24'))
        arc_grad.setColorAt(0.80, QColor('#FB7185'))
        arc_grad.setColorAt(1.00, QColor('#818CF8'))
        p.setPen(QPen(arc_grad, 2.4, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(curve)

        node_ts = [0.07 + i * (0.86 / 5.0) for i in range(6)]
        active_idx = DISPLAY_TIMES.index(self._active_prayer) if self._active_prayer in DISPLAY_TIMES else 0

        for idx, (name, t) in enumerate(zip(DISPLAY_TIMES, node_ts)):
            pt = self._point_on_arc(t, left, right, base_y, ctrl_y)
            is_next = idx == active_idx
            accent = QColor(PRAYER_ACCENTS.get(name, '#A78BFA'))
            if is_next:
                halo = QColor(accent)
                halo.setAlpha(72)
                p.setPen(Qt.NoPen)
                p.setBrush(halo)
                p.drawEllipse(pt, 9.0, 9.0)
                p.setPen(QPen(QColor('#FFFFFF' if self._light_glass else '#0F172A'), 1.5))
                p.setBrush(accent)
                p.drawEllipse(pt, 4.8, 4.8)
            else:
                idle_fill = QColor(148, 163, 184, 180) if self._light_glass else QColor(255, 255, 255, 115)
                p.setPen(QPen(QColor('#FFFFFF' if self._light_glass else '#0F172A'), 1.4))
                p.setBrush(idle_fill)
                p.drawEllipse(pt, 3.2, 3.2)

        if self._progress is not None:
            frac = max(0.0, min(1.0, self._progress / 1000.0))
            if active_idx == 0:
                t_now = 0.015 + frac * (node_ts[0] - 0.015)
            else:
                t_prev = node_ts[active_idx - 1]
                t_now = t_prev + frac * (node_ts[active_idx] - t_prev)
            cur_pt = self._point_on_arc(t_now, left, right, base_y, ctrl_y)
            glow = QColor(PRAYER_ACCENTS.get(self._active_prayer, '#A78BFA'))
            glow.setAlpha(155)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(cur_pt, 6.8, 6.8)
            p.setBrush(QColor('#0F172A' if self._light_glass else '#FFFFFF'))
            p.drawEllipse(cur_pt, 3.6, 3.6)


class CardButton(QPushButton):
    def __init__(self, glyph, tooltip, parent=None):
        super().__init__('', parent)
        self.glyph = glyph
        self._light_glass = False
        self.setFixedSize(28, 28)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCursor(Qt.PointingHandCursor)

    def set_light_glass(self, light):
        light = bool(light)
        if self._light_glass != light:
            self._light_glass = light
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fg = QColor('#334155') if self._light_glass else QColor(255, 255, 255, 210)
        if self.isChecked():
            fg = QColor('#4338CA') if self._light_glass else QColor('#FFFFFF')
        p.setPen(QPen(fg, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        p.translate(cx - 14.0, cy - 14.0)
        if self.glyph == 'pin':
            path = QPainterPath(QPointF(11.0, 7.2))
            path.lineTo(17.0, 7.2)
            path.lineTo(16.2, 12.8)
            path.lineTo(18.6, 15.2)
            path.lineTo(9.4, 15.2)
            path.lineTo(11.8, 12.8)
            path.closeSubpath()
            if self.isChecked():
                fill = QColor(67, 56, 202, 165) if self._light_glass else QColor(255, 255, 255, 195)
                p.setBrush(fill)
            p.drawPath(path)
            p.drawLine(QPointF(14.0, 15.2), QPointF(14.0, 20.8))
        elif self.glyph == 'size':
            p.drawLine(QPointF(9.0, 19.0), QPointF(19.0, 9.0))
            p.drawLine(QPointF(14.5, 9.0), QPointF(19.0, 9.0))
            p.drawLine(QPointF(19.0, 9.0), QPointF(19.0, 13.5))
            p.drawLine(QPointF(9.0, 14.5), QPointF(9.0, 19.0))
            p.drawLine(QPointF(9.0, 19.0), QPointF(13.5, 19.0))
        else:
            p.drawEllipse(QRectF(11.0, 11.0, 6.0, 6.0))
            p.save()
            p.translate(14.0, 14.0)
            for _ in range(8):
                p.drawLine(QPointF(0, -5.0), QPointF(0, -7.2))
                p.rotate(45)
            p.restore()


def paint_glass(widget):
    """Exact visual match to .wp-* + .glass-dark/.glass-light with smooth 32-bit RGBA antialiasing."""
    p = QPainter(widget)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    theme_name = getattr(getattr(widget, 'settings', None), 'glass_theme', 'midnight')
    palette = _GLASS_PALETTES.get(theme_name, _GLASS_PALETTES['midnight'])
    active_prayer = getattr(widget, '_active_prayer', None) or 'Fajr'
    accent = QColor(PRAYER_ACCENTS.get(active_prayer, '#A78BFA'))
    alpha = 238

    rect = QRectF(widget.rect()).adjusted(6.0, 4.0, -6.0, -8.0)
    radius = 24.0 if rect.height() <= 156 else 26.0

    # Soft multi-layered anti-aliased drop shadow (possible now via true 32-bit alpha!)
    p.setPen(Qt.NoPen)
    base_shadow = (15, 23, 42) if palette['light'] else (3, 7, 18)
    for dy, expand, a in ((4.5, 2.5, 22), (3.0, 1.2, 34), (1.5, 0.3, 42)):
        p.setBrush(QColor(*base_shadow, a if not palette['light'] else a // 2))
        p.drawRoundedRect(rect.adjusted(-expand, dy - expand * 0.4, expand, dy + expand * 0.4),
                          radius + expand, radius + expand)

    shape = QPainterPath()
    shape.addRoundedRect(rect, radius, radius)

    # 1. Deep silky gradient matching HTML .wp-* composite
    c0, c1, c2 = palette['bg_stops']
    bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
    bg.setColorAt(0.0, QColor(*c0, alpha))
    bg.setColorAt(0.52, QColor(*c1, alpha))
    bg.setColorAt(1.0, QColor(*c2, alpha))
    p.setBrush(bg)
    p.setPen(Qt.NoPen)
    p.drawPath(shape)

    p.save()
    p.setClipPath(shape)

    # 2. Exact HTML radial gradients (top-left indigo/active, top-center purple, bottom-right cyan)
    tl = palette['tl_glow']
    g_tl = QRadialGradient(QPointF(rect.left() + rect.width() * 0.14, rect.top() + rect.height() * 0.14),
                           max(rect.width() * 0.65, 220.0))
    g_tl.setColorAt(0.0, QColor(*tl))
    g_tl.setColorAt(1.0, QColor(tl[0], tl[1], tl[2], 0))
    p.setBrush(g_tl)
    p.drawRect(rect)

    # Active-prayer subtle ambient orb in top-left (matches HTML ambient-orb)
    g_act = QRadialGradient(QPointF(rect.left() + rect.width() * 0.06, rect.top() + rect.height() * 0.06),
                            max(rect.width() * 0.46, 150.0))
    g_act.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 38 if not palette['light'] else 26))
    g_act.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
    p.setBrush(g_act)
    p.drawRect(rect)

    tc = palette['tc_glow']
    g_tc = QRadialGradient(QPointF(rect.left() + rect.width() * 0.55, rect.top() + rect.height() * 0.10),
                           max(rect.width() * 0.52, 160.0))
    g_tc.setColorAt(0.0, QColor(*tc))
    g_tc.setColorAt(1.0, QColor(tc[0], tc[1], tc[2], 0))
    p.setBrush(g_tc)
    p.drawRect(rect)

    br = palette['br_glow']
    g_br = QRadialGradient(QPointF(rect.right() - rect.width() * 0.14, rect.bottom() - rect.height() * 0.14),
                           max(rect.width() * 0.62, 200.0))
    g_br.setColorAt(0.0, QColor(*br))
    g_br.setColorAt(1.0, QColor(br[0], br[1], br[2], 0))
    p.setBrush(g_br)
    p.drawRect(rect)

    # 3. Exact .glass-dark / .glass-light frosted overlay: 145deg rgba(255,255,255,0.14) -> 0.05
    gt, gb = palette['glass_top'], palette['glass_bot']
    glass = QLinearGradient(rect.topLeft(), rect.bottomRight())
    glass.setColorAt(0.0, QColor(*gt))
    glass.setColorAt(1.0, QColor(*gb))
    p.setBrush(glass)
    p.drawRect(rect)

    # 4. Crisp inset top highlight (matches CSS inset 0 1px 0 rgba(255,255,255,0.28))
    inner_rect = rect.adjusted(1.2, 1.2, -1.2, -1.2)
    it = palette['inner_top']
    top_rim = QLinearGradient(inner_rect.topLeft(), inner_rect.bottomLeft())
    top_rim.setColorAt(0.0, QColor(*it))
    top_rim.setColorAt(0.18, QColor(it[0], it[1], it[2], 0))
    top_rim.setColorAt(1.0, QColor(it[0], it[1], it[2], 0))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(top_rim, 1.0))
    p.drawRoundedRect(inner_rect, max(4.0, radius - 1.2), max(4.0, radius - 1.2))
    p.restore()

    # 5. Clean uniform subtle 1px border (matches CSS border: 1px solid rgba(255,255,255,0.18))
    b = palette['border']
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(*b), 1.05))
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), max(4.0, radius - 0.5), max(4.0, radius - 0.5))


def apply_card_theme(w, prayer_name=None):
    """Exact CSS typography and color tokens from the HTML showcase."""
    theme_name = getattr(getattr(w, 'settings', None), 'glass_theme', 'midnight')
    light = is_light_glass(theme_name)
    accent_hex = PRAYER_ACCENTS.get(prayer_name or 'Fajr', '#A78BFA')
    accent_text = PRAYER_ACCENTS_LIGHT.get(prayer_name or 'Fajr', '#6D28D9') if light else PRAYER_ACCENTS_BRIGHT.get(prayer_name or 'Fajr', '#C4B5FD')
    card_style = getattr(getattr(w, 'settings', None), 'card_style', 'aurora')

    fg = '#0F172A' if light else '#F8FAFC'
    muted = '#475569' if light else 'rgba(255,255,255,168)'
    soft_muted = '#64748B' if light else 'rgba(255,255,255,140)'
    btn_hover = 'rgba(15,23,42,22)' if light else 'rgba(255,255,255,34)'
    btn_checked = 'rgba(79,70,229,34)' if light else 'rgba(255,255,255,46)'
    btn_checked_border = 'rgba(99,102,241,90)' if light else 'rgba(255,255,255,88)'
    divider_bg = 'rgba(15,23,42,36)' if light else 'rgba(255,255,255,38)'

    tile_active_bg = _rgba(accent_hex, 60 if light else 62)
    tile_active_border = _rgba(accent_text, 130 if light else 142)
    past_name = 'rgba(71,85,105,128)' if light else 'rgba(255,255,255,112)'
    past_time = 'rgba(51,65,85,138)' if light else 'rgba(255,255,255,128)'
    dock_bg = 'rgba(15,23,42,14)' if light else 'rgba(0,0,0,52)'
    dock_border = 'rgba(15,23,42,22)' if light else 'rgba(255,255,255,26)'
    footer_sep = 'rgba(15,23,42,18)' if light else 'rgba(255,255,255,18)'

    if card_style == 'focus':
        times_dock_qss = f'QFrame#timesPanel {{ background: {dock_bg}; border: 1px solid {dock_border}; border-radius: 16px; }}'
    else:
        times_dock_qss = 'QFrame#timesPanel { background: transparent; border: none; }'

    w.setStyleSheet(f'''
        QWidget#prayerCard {{ font-family: '{UI_FONT}'; color: {fg}; }}
        QLabel {{ background: transparent; border: none; color: {fg}; }}
        QPushButton {{ background: transparent; border: 1px solid transparent; border-radius: 14px; padding: 0; }}
        QPushButton:hover {{ background: {btn_hover}; }}
        QPushButton:checked {{ background: {btn_checked}; border: 1px solid {btn_checked_border}; }}
        QFrame#headerDivider {{ background: {divider_bg}; border: none; }}
        QFrame#footerDivider {{ background: {footer_sep}; border: none; }}
        {times_dock_qss}
        QFrame#timeTile {{ background: transparent; border: none; }}
        QLabel#nextTitle {{ font-size: 16px; font-weight: 600; color: {fg}; }}
        QLabel#summaryCountdown {{
            font-family: '{UI_FONT}';
            font-size: 19px;
            font-weight: 700;
            color: {fg};
        }}
        QLabel#summaryCountdown[pill="true"] {{
            background: {tile_active_bg};
            border: 1px solid {tile_active_border};
            border-radius: 12px;
            padding: 2px 11px;
            font-size: 15px;
        }}
        QLabel#heroCountdown {{
            font-family: '{UI_FONT}';
            font-size: 28px;
            font-weight: 700;
            color: {fg};
        }}
        QLabel#atLabel {{ font-size: 12px; color: {muted}; }}
        QLabel#prayerName {{ font-size: 12px; color: {muted}; }}
        QLabel#prayerTime {{ font-family: '{UI_FONT}'; font-size: 14px; font-weight: 600; color: {fg}; }}
        QLabel#prayerName[past="true"] {{ color: {past_name}; }}
        QLabel#prayerTime[past="true"] {{ color: {past_time}; }}
        QLabel#prayerName[next="true"] {{ color: {fg}; font-weight: 600; }}
        QLabel#prayerTime[next="true"] {{ color: {fg}; font-weight: 700; }}
        QLabel#hijriLabel {{ font-size: 12px; color: {muted}; }}
        QLabel#methodPill {{
            font-size: 12px;
            color: {muted};
            background: transparent;
            padding: 2px 10px;
        }}
        QLabel#methodPill:hover {{ color: {fg}; }}
        QLabel#locationLabel {{ font-size: 12px; font-weight: 600; color: {fg}; }}
        QLabel#footerLabel {{ font-size: 11px; color: {soft_muted}; }}
    ''')

    w.next_dot.set_color(accent_hex)
    w.progress_bar.set_theme(accent_hex, light)
    w.method_label.set_light_glass(light)
    for tile, _ in w.tiles.values():
        tile.set_visual_mode(light, card_style == 'focus')
    for btn in (w.size_button, w.pin_button, w.settings_button):
        btn.set_light_glass(light)


def build_card(w):
    w.setObjectName('prayerCard')
    w.outer_layout = QVBoxLayout(w)
    w.outer_layout.setContentsMargins(24, 20, 24, 18)
    w.outer_layout.setSpacing(10)

    top = QHBoxLayout()
    top.setSpacing(8)
    w.next_dot = GlowingDot()
    top.addWidget(w.next_dot)
    w.next_label = QLabel('Выбрать город')
    w.next_label.setObjectName('nextTitle')
    w.next_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    top.addWidget(w.next_label, 1)
    w.summary_countdown = QLabel('—:—:—')
    w.summary_countdown.setObjectName('summaryCountdown')
    top.addWidget(w.summary_countdown)
    w.header_divider = QFrame()
    w.header_divider.setObjectName('headerDivider')
    w.header_divider.setFixedSize(1, 16)
    top.addSpacing(4)
    top.addWidget(w.header_divider)
    top.addSpacing(2)
    w.size_button = CardButton('size', 'Компактный / широкий виджет')
    w.size_button.clicked.connect(w.toggle_size)
    top.addWidget(w.size_button)
    w.pin_button = CardButton('pin', 'Закрепить на рабочем столе')
    w.pin_button.setCheckable(True)
    w.pin_button.clicked.connect(w.set_pinned)
    top.addWidget(w.pin_button)
    w.settings_button = CardButton('settings', 'Город, стиль и расчёт времени')
    w.settings_button.clicked.connect(w.open_settings)
    top.addWidget(w.settings_button)
    w.outer_layout.addLayout(top)

    w.progress_bar = GlowProgressBar()
    w.progress_bar.setObjectName('prayerProgress')
    w.progress_bar.setAccessibleName('Ход времени до следующего намаза')
    w.progress_bar.setToolTip('Прогресс интервала от предыдущего намаза')
    w.progress_bar.hide()
    w.outer_layout.addWidget(w.progress_bar)

    w.hero_panel = QWidget()
    hero = QHBoxLayout(w.hero_panel)
    hero.setContentsMargins(0, 2, 0, 0)
    hero.setSpacing(12)
    w.hero_icon = PrayerIcon('Asr')
    w.hero_icon.setFixedSize(44, 44)
    hero.addWidget(w.hero_icon)
    hero_text = QVBoxLayout()
    hero_text.setContentsMargins(0, 0, 0, 0)
    hero_text.setSpacing(2)
    w.countdown = QLabel('—:—:—')
    w.countdown.setObjectName('heroCountdown')
    hero_text.addWidget(w.countdown)
    w.at_label = QLabel('')
    w.at_label.setObjectName('atLabel')
    hero_text.addWidget(w.at_label)
    hero.addLayout(hero_text, 1)
    w.outer_layout.addWidget(w.hero_panel)

    w.arc_widget = CelestialArc()
    w.arc_widget.hide()
    w.outer_layout.addWidget(w.arc_widget)

    w.times_panel = QFrame()
    w.times_panel.setObjectName('timesPanel')
    w.times_grid = QHBoxLayout(w.times_panel)
    w.times_grid.setContentsMargins(0, 6, 0, 4)
    w.times_grid.setSpacing(8)
    w.tiles = {}
    for name in DISPLAY_TIMES:
        tile = PrayerTile(name)
        column = QVBoxLayout(tile)
        column.setContentsMargins(4, 12, 4, 12)
        column.setSpacing(5)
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
        w.times_grid.addWidget(tile, 1)
        w.tiles[name] = tile, value
    w.outer_layout.addWidget(w.times_panel)

    w.footer_divider = QFrame()
    w.footer_divider.setObjectName('footerDivider')
    w.footer_divider.setFixedHeight(1)
    w.outer_layout.addWidget(w.footer_divider)

    w.date_row = QHBoxLayout()
    w.date_row.setContentsMargins(0, 2, 0, 0)
    w.date_row.setSpacing(8)
    w.hijri_label = QLabel('')
    w.hijri_label.setObjectName('hijriLabel')
    w.hijri_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    w.date_row.addWidget(w.hijri_label, 1)
    w.method_label = ClickablePill('')
    w.method_label.setObjectName('methodPill')
    w.method_label.clicked.connect(w.open_settings)
    w.date_row.addWidget(w.method_label, 0, Qt.AlignCenter)
    w.location = QLabel('')
    w.location.setObjectName('locationLabel')
    w.location.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    w.location.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    w.date_row.addWidget(w.location, 1)
    w.outer_layout.addLayout(w.date_row)

    w.footer = QLabel('Выберите город в настройках')
    w.footer.setObjectName('footerLabel')
    w.footer.setWordWrap(True)
    w.footer.hide()
    w.outer_layout.addWidget(w.footer)

    apply_card_theme(w)
