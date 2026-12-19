"""Compact, non-taskbar companion shown while Lecture Studio is minimized."""
import math

from PyQt5.QtCore import (QAbstractAnimation, QEasingCurve, QParallelAnimationGroup,
                          QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt,
                          QTimer, QVariantAnimation, pyqtSignal)
from PyQt5.QtGui import (QColor, QCursor, QIcon, QLinearGradient, QPainter,
                         QPainterPath, QPen, QPixmap, QRadialGradient)
from PyQt5.QtWidgets import (QApplication, QBoxLayout, QDialog, QFrame,
                             QHBoxLayout, QLabel, QLayout, QToolButton,
                             QVBoxLayout, QWidget)

from annie.gui.animations import animations_enabled
from annie.gui.design import MONO_FONT, UI_FONT, current_palette, vector_icon
from annie.utils import nu_links

DOCK_STYLES = (
    ('velvet', '01 · Velvet Two-Tier', 'Labeled portal tiles + breathing Halo Orb'),
    ('capsule', '02 · Ultra-Slim Capsule', 'Single-row floating bar + compact Studio Pill'),
    ('compact', '03 · Compact Badge', 'Tighter icon dock + Ready / Live status badge'),
)

DOCK_ICON_STYLES = (
    ('duotone', '01 · Duotone Glass', 'Uniform rounded strokes + semantic glass tints'),
    ('frosted', '02 · Frosted Gem', 'Gradient squircle badges with white glyphs'),
    ('mono', '03 · Adaptive Mono', 'Theme-matched strokes glowing on hover'),
)


def _rgba_from_css(css_str, fallback=(129, 140, 248, 48)):
    if isinstance(css_str, str) and css_str.startswith('rgba('):
        try:
            parts = [float(x.strip()) for x in css_str[5:-1].split(',')]
            if len(parts) == 4:
                r, g, b, a = parts
                alpha = int(round(a * 255)) if a <= 1.0 else int(round(a))
                return QColor(int(r), int(g), int(b), max(0, min(255, alpha)))
        except (TypeError, ValueError):
            pass
    return QColor(*fallback)


def portal_icon(portal: str, style: str = 'duotone', size: int = 24, theme_pal=None) -> QIcon:
    """Render crisp HiDPI harmonic vector portal icons for Moodle, Registrar, MyNU, and LibCal."""
    pal = theme_pal or current_palette()
    is_light = bool(pal.get('light', False))
    dpr = 2.0
    px_size = max(16, int(round(size * dpr)))
    pm = QPixmap(px_size, px_size)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size) / 24.0
    p.scale(s, s)

    if style == 'frosted':
        grads = {
            'Moodle': ('#F59E0B', '#EA580C'),
            'Registrar': ('#38BDF8', '#2563EB'),
            'MyNU': ('#818CF8', '#6D28D9'),
            'LibCal': ('#34D399', '#059669'),
        }
        c_top, c_bot = grads.get(portal, ('#818CF8', '#6366F1'))
        tile = QRectF(1.5, 1.5, 21.0, 21.0)
        gr = QLinearGradient(tile.topLeft(), tile.bottomRight())
        gr.setColorAt(0.0, QColor(c_top))
        gr.setColorAt(1.0, QColor(c_bot))
        p.setPen(QPen(QColor(255, 255, 255, 55), 0.8))
        p.setBrush(gr)
        p.drawRoundedRect(tile, 6.2, 6.2)

        # Draw crisp white glyph centered inside tile
        p.translate(12.0, 12.0)
        p.scale(0.68, 0.68)
        p.translate(-12.0, -12.0)
        stroke_col = QColor('#FFFFFF')
        fill_col = Qt.NoBrush
        dot_col = QColor('#FFFFFF')
        pen_w = 2.1
    elif style == 'mono':
        stroke_col = QColor(pal['text'])
        fill_col = _rgba_from_css(pal.get('accent_soft_rgba'))
        dot_col = QColor(pal['accent'])
        pen_w = 1.85
    else:
        # 'duotone' (default)
        semantic = {
            'Moodle': ('#D97706' if is_light else '#FBBF24', (251, 191, 36, 54)),
            'Registrar': ('#0284C7' if is_light else '#38BDF8', (56, 189, 248, 52)),
            'MyNU': ('#4F46E5' if is_light else '#A5B4FC', (129, 140, 248, 56)),
            'LibCal': ('#059669' if is_light else '#34D399', (52, 211, 153, 52)),
        }
        hx, rgba = semantic.get(portal, ('#818CF8', (129, 140, 248, 52)))
        stroke_col = QColor(hx)
        fill_col = QColor(*rgba)
        dot_col = QColor(hx)
        pen_w = 1.85

    pen = QPen(stroke_col, pen_w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)

    if portal == 'Moodle':
        # Mortarboard diamond + cap base + tassel
        diamond = QPainterPath()
        diamond.moveTo(3.0, 9.5)
        diamond.lineTo(12.0, 5.0)
        diamond.lineTo(21.0, 9.5)
        diamond.lineTo(12.0, 14.0)
        diamond.closeSubpath()
        p.setBrush(fill_col)
        p.drawPath(diamond)

        cap_base = QPainterPath()
        cap_base.moveTo(6.5, 11.6)
        cap_base.lineTo(6.5, 16.0)
        cap_base.cubicTo(6.5, 17.8, 9.0, 19.2, 12.0, 19.2)
        cap_base.cubicTo(15.0, 19.2, 17.5, 17.8, 17.5, 16.0)
        cap_base.lineTo(17.5, 11.6)
        p.setBrush(Qt.NoBrush)
        p.drawPath(cap_base)
        p.drawLine(QPointF(20.5, 10.2), QPointF(20.5, 15.6))

    elif portal == 'Registrar':
        # Academic transcript sheet + check line
        sheet = QPainterPath()
        sheet.addRoundedRect(QRectF(5.0, 3.5, 14.0, 17.0), 3.0, 3.0)
        p.setBrush(fill_col)
        p.drawPath(sheet)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(8.5, 8.5), QPointF(15.5, 8.5))
        p.drawLine(QPointF(8.5, 12.0), QPointF(15.5, 12.0))
        check = QPainterPath()
        check.moveTo(8.5, 15.6)
        check.lineTo(10.5, 17.4)
        check.lineTo(14.8, 13.8)
        p.drawPath(check)

    elif portal == 'MyNU':
        # Crisp vector NU campus crest
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(3.5, 4.0, 17.0, 16.0), 4.5, 4.5)
        p.setBrush(fill_col)
        p.drawPath(frame)
        p.setBrush(Qt.NoBrush)
        n_path = QPainterPath()
        n_path.moveTo(7.4, 15.5)
        n_path.lineTo(7.4, 8.8)
        n_path.lineTo(11.6, 15.5)
        n_path.lineTo(11.6, 8.8)
        p.drawPath(n_path)
        u_path = QPainterPath()
        u_path.moveTo(14.2, 8.8)
        u_path.lineTo(14.2, 13.1)
        u_path.cubicTo(14.2, 15.6, 18.6, 15.6, 18.6, 13.1)
        u_path.lineTo(18.6, 8.8)
        p.drawPath(u_path)

    else:
        # LibCal: calendar grid + focus booking dots
        cal = QPainterPath()
        cal.addRoundedRect(QRectF(4.0, 5.0, 16.0, 15.0), 3.0, 3.0)
        p.setBrush(fill_col)
        p.drawPath(cal)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(4.0, 9.6), QPointF(20.0, 9.6))
        p.drawLine(QPointF(8.5, 3.4), QPointF(8.5, 6.5))
        p.drawLine(QPointF(15.5, 3.4), QPointF(15.5, 6.5))
        p.setPen(Qt.NoPen)
        p.setBrush(dot_col)
        for cx, cy in ((9.0, 13.5), (15.0, 13.5), (12.0, 16.8)):
            p.drawEllipse(QPointF(cx, cy), 1.25, 1.25)

    p.end()
    return QIcon(pm)


def _dock_mini_icon(kind: str, color: str, size: int = 13) -> QIcon:
    """Render crisp HiDPI mini control icons for focus pause/play and ambient audio."""
    dpr = 2.0
    px = max(16, int(round(size * dpr)))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size) / 16.0
    p.scale(s, s)
    col = QColor(color)
    pen = QPen(col, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    if kind == 'pause':
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(4.2, 3.4, 2.5, 9.2), 1.1, 1.1)
        p.drawRoundedRect(QRectF(9.3, 3.4, 2.5, 9.2), 1.1, 1.1)
    elif kind == 'play':
        tri = QPainterPath()
        tri.moveTo(5.0, 3.4)
        tri.lineTo(12.2, 8.0)
        tri.lineTo(5.0, 12.6)
        tri.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPath(tri)
    elif kind == 'sound_on':
        cone = QPainterPath()
        cone.moveTo(3.0, 6.4)
        cone.lineTo(5.6, 6.4)
        cone.lineTo(8.8, 3.8)
        cone.lineTo(8.8, 12.2)
        cone.lineTo(5.6, 9.6)
        cone.lineTo(3.0, 9.6)
        cone.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPath(cone)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
        p.drawArc(QRectF(8.6, 5.2, 3.4, 5.6), -45 * 16, 90 * 16)
        p.drawArc(QRectF(9.6, 3.4, 4.8, 9.2), -45 * 16, 90 * 16)
    else:
        # sound_off
        cone = QPainterPath()
        cone.moveTo(3.0, 6.4)
        cone.lineTo(5.6, 6.4)
        cone.lineTo(8.8, 3.8)
        cone.lineTo(8.8, 12.2)
        cone.lineTo(5.6, 9.6)
        cone.lineTo(3.0, 9.6)
        cone.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPath(cone)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
        p.drawLine(QPointF(10.5, 5.8), QPointF(14.0, 10.2))
        p.drawLine(QPointF(14.0, 5.8), QPointF(10.5, 10.2))

    p.end()
    return QIcon(pm)


class DockMarkWidget(QWidget):
    """Paints Lecture Studio's logo mark with optional Halo Orb ring and live status dot."""

    def __init__(self, dock, parent=None):
        super().__init__(parent)
        self._dock = dock
        self._halo_mode = False
        self._circular = False
        self.setFixedSize(36, 36)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def configure(self, box_size: int, circular: bool = False, halo: bool = False):
        self._circular = circular
        self._halo_mode = halo
        self.setFixedSize(box_size, box_size)
        self.update()

    def paintEvent(self, _event):
        pal = current_palette()
        recording = getattr(self._dock, '_recording', False)
        focus = getattr(self._dock, '_focus_state', None) or {}
        focus_active = bool(focus.get('active')) and not recording
        focus_paused = bool(focus.get('paused'))
        focus_fraction = max(0.0, min(1.0, float(focus.get('fraction') or 0.0)))

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.0, 0.0, w, h)

        if self._halo_mode:
            ring_rect = rect.adjusted(2.5, 2.5, -2.5, -2.5)
            ring_css = pal['danger_soft_rgba'] if recording else (
                pal['warn_soft_rgba'] if (focus_active and focus_paused) else pal['accent_soft_rgba']
            )
            ring_bg = _rgba_from_css(ring_css)
            ring_col_hex = pal['danger'] if recording else (
                pal['warn'] if (focus_active and focus_paused) else pal['accent']
            )
            ring_bd = QColor(ring_col_hex)
            ring_bd.setAlpha(155 if recording else (80 if focus_active else 108))
            p.setBrush(ring_bg)
            p.setPen(QPen(ring_bd, 1.15))
            p.drawEllipse(ring_rect)

            if focus_active:
                span = int(round(-360 * 16 * max(0.04, focus_fraction)))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(ring_col_hex), 2.5, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(ring_rect, 90 * 16, span)

            inset = max(6.5, w * 0.165)
            mark_rect = rect.adjusted(inset, inset, -inset, -inset)
            rad = mark_rect.width() / 2.0
        else:
            mark_rect = rect.adjusted(1.0, 1.0, -1.0, -1.0)
            rad = mark_rect.width() / 2.0 if self._circular else max(8.0, mark_rect.width() * 0.30)

        bg = QLinearGradient(mark_rect.topLeft(), mark_rect.bottomRight())
        bg.setColorAt(0.0, QColor('#1E1B4B'))
        bg.setColorAt(0.55, QColor('#3730A3'))
        bg.setColorAt(1.0, QColor('#0E7490'))
        rim_hex = pal['danger'] if recording else (
            pal['warn'] if (focus_active and focus_paused) else pal['accent']
        )
        rim = QColor(rim_hex)
        rim.setAlpha(215 if recording else (185 if focus_active else 125))
        p.setBrush(bg)
        p.setPen(QPen(rim, 1.2))
        p.drawRoundedRect(mark_rect, rad, rad)

        # Draw crisp 'A' apex + cyan pillar centered strictly inside mark_rect
        cx = mark_rect.center().x()
        cy = mark_rect.center().y()
        scale = mark_rect.width() / 36.0
        a_pen = QPen(QColor('#F8FAFC'), max(1.8, 2.9 * scale), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(a_pen)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(cx, cy - 7.8 * scale), QPointF(cx - 6.8 * scale, cy + 7.2 * scale))
        p.drawLine(QPointF(cx, cy - 7.8 * scale), QPointF(cx + 6.8 * scale, cy + 7.2 * scale))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#A7F3D0'))
        bar_w = 2.8 * scale
        bar_h = 6.2 * scale
        p.drawRoundedRect(QRectF(cx - bar_w / 2.0, cy + 1.2 * scale, bar_w, bar_h), bar_w / 2.0, bar_w / 2.0)

        if self._halo_mode:
            dot_col = QColor(
                pal['danger'] if recording else (
                    pal['warn'] if (focus_active and focus_paused) else (
                        pal['accent'] if focus_active else pal['success']
                    )
                )
            )
            ring_r = (rect.width() - 5.0) / 2.0 - 1.2
            ang = math.radians(42.0)
            dot_pt = QPointF(rect.center().x() + ring_r * math.cos(ang),
                             rect.center().y() + ring_r * math.sin(ang))
            p.setBrush(dot_col)
            p.setPen(QPen(QColor(pal['bg']), 1.6))
            p.drawEllipse(dot_pt, 3.8, 3.8)


class AudioLevelMeter(QWidget):
    """A smoothed volume meter; silence stays flat, even during recording."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(94, 24)
        self.setAccessibleName('Recording audio volume')
        self._active = False
        self._vertical = False
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._target = self._level = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def set_active(self, active):
        self._active = active
        if not active:
            self._target = self._level = 0.0
        self.setVisible(active)
        self._sync_timer()
        self.update()

    def update_level(self, level, _is_hearing=False):
        if self._active:
            self._target = max(0.0, min(1.0, float(level)))

    def set_vertical(self, vertical):
        self._vertical = vertical
        self.setFixedSize(24, 94) if vertical else self.setFixedSize(94, 24)
        self.update()

    def _sync_timer(self):
        if self._active and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def _tick(self):
        self._level += (self._target - self._level) * 0.3
        self._target *= 0.93
        self.update()

    def paintEvent(self, event):
        pal = current_palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._vertical:
            painter.translate(self.width(), 0)
            painter.rotate(90)
        painter.setPen(Qt.NoPen)
        lit_col = QColor(pal['danger'] if self._active else pal['accent'])
        dim_col = QColor(pal['border_hi'])
        dim_col.setAlpha(95)
        for index in range(18):
            height = 5 + 17 * (1 - abs(index - 8.5) / 10)
            lit = self._level > (index + 0.5) / 18
            painter.setBrush(lit_col if lit else dim_col)
            painter.drawRoundedRect(QRectF(index * 5.2, (24 - height) / 2, 3, height), 1.5, 1.5)


class GlassDockShell(QFrame):
    """Custom antialiased Calm Glass backdrop with hover lift & recording pulse for StudioDock."""

    def __init__(self, dock):
        super().__init__(dock)
        self._dock = dock
        self.setObjectName('dockShell')
        self._hover_t = 0.0
        self._hover_anim = None
        self._rec_phase = 0.0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(50)
        self._pulse_timer.timeout.connect(self._step_rec_pulse)

    def _step_rec_pulse(self):
        if getattr(self._dock, '_recording', False) and self.isVisible():
            self._rec_phase = (self._rec_phase + 0.16) % (2.0 * math.pi)
            self.update()
        else:
            self._pulse_timer.stop()

    def sync_recording_pulse(self, active):
        if active and animations_enabled(self._dock) and self.isVisible():
            if not self._pulse_timer.isActive():
                self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._rec_phase = 0.0

    def animate_hover(self, target):
        if self._hover_anim is not None:
            self._hover_anim.stop()
            self._hover_anim = None
        if not animations_enabled(self._dock) or not self.isVisible():
            self._hover_t = float(target)
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setDuration(150)
        anim.setStartValue(self._hover_t)
        anim.setEndValue(float(target))
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(lambda v: (setattr(self, '_hover_t', float(v)), self.update()))
        anim.finished.connect(lambda: setattr(self, '_hover_anim', None))
        self._hover_anim = anim
        anim.start(QAbstractAnimation.DeleteWhenStopped)

    def paintEvent(self, _event):
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        if rect.width() <= 2 or rect.height() <= 2:
            return
        compact = getattr(self._dock, '_compact', False)
        recording = getattr(self._dock, '_recording', False)
        dock_style = getattr(self._dock, '_dock_style', 'velvet')
        if compact or dock_style == 'capsule':
            radius = min(rect.width(), rect.height()) / 2.0
        elif dock_style == 'compact':
            radius = 22.0
        else:
            radius = 24.0

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        c0, c1, c2 = pal['bg_grad']
        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        alpha = 248 if pal['light'] else min(248, int(234 + 10 * self._hover_t))
        for stop, hx in ((0.0, c0), (0.55, c1), (1.0, c2)):
            col = QColor(hx)
            col.setAlpha(alpha)
            bg.setColorAt(stop, col)
        p.fillPath(path, bg)

        p.save()
        p.setClipPath(path)
        glow_src = pal['glow_tl']
        glow_col = QColor(pal['danger']) if recording else QColor(glow_src[0], glow_src[1], glow_src[2])
        glow = QRadialGradient(QPointF(rect.left() + rect.width() * 0.22, rect.top() + rect.height() * 0.22),
                               max(rect.width(), rect.height()) * 0.72)
        pulse_boost = int(32 * (0.5 + 0.5 * math.sin(self._rec_phase))) if recording else int(24 * self._hover_t)
        base_alpha = 68 if recording else (46 if pal['light'] else 74)
        glow_col.setAlpha(min(130, base_alpha + pulse_boost))
        glow.setColorAt(0.0, glow_col)
        zero = QColor(glow_col)
        zero.setAlpha(0)
        glow.setColorAt(1.0, zero)
        p.fillRect(rect, glow)

        sheen = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + 26.0))
        sheen.setColorAt(0.0, QColor(255, 255, 255, 42 if pal['light'] else int(24 + 14 * self._hover_t)))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 26.0), sheen)
        p.restore()

        rim = QColor(pal['danger'] if recording else (pal['accent'] if self._hover_t > 0.35 else pal['border_hi']))
        if recording:
            rim.setAlpha(min(245, 165 + int(65 * (0.5 + 0.5 * math.sin(self._rec_phase)))))
        elif self._hover_t > 0.05:
            rim.setAlpha(min(220, 130 + int(85 * self._hover_t)))
        p.setPen(QPen(rim, 1.35 if recording else (1.15 + 0.25 * self._hover_t)))
        p.drawPath(path)


class StudioDock(QDialog):
    restore_requested = pyqtSignal()
    focus_toggle_requested = pyqtSignal()
    ambient_toggle_requested = pyqtSignal()
    EDGE_DISTANCE = 80
    EDGE_GAP = 6

    def __init__(self, dock_style=None, icon_style=None):
        # Intentionally unowned: Windows must not hide this when Studio hides.
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle('Annie · Mini studio')
        self.setAttribute(Qt.WA_TranslucentBackground)
        from annie import config as cfg
        valid_styles = {k for k, _, _ in DOCK_STYLES}
        valid_icons = {k for k, _, _ in DOCK_ICON_STYLES}
        self._dock_style = dock_style if dock_style in valid_styles else (
            cfg.DOCK_STYLE if cfg.DOCK_STYLE in valid_styles else 'velvet'
        )
        self._icon_style = icon_style if icon_style in valid_icons else (
            cfg.DOCK_ICON_STYLE if cfg.DOCK_ICON_STYLE in valid_icons else 'duotone'
        )

        self._animation = None
        self._closing = False
        self._drag_offset = None
        self._saved_position = None
        self._saved_geometry = None
        self._compact = False
        self._vertical = False
        self._recording = False
        self._focus_state = {
            'active': False,
            'running': False,
            'paused': False,
            'subject': '',
            'clock': '',
            'fraction': 0.0,
            'prayer_nudge': '',
            'ambient_mode': 'off',
            'ambient_playing': False,
        }
        self._press_position = None
        self._dragged = False
        self._collapse_timer = QTimer(self)
        self._collapse_timer.setSingleShot(True)
        self._collapse_timer.setInterval(3000)
        self._collapse_timer.timeout.connect(self._collapse_if_away)

        self.resize(348, 148)
        outer = QVBoxLayout(self)
        outer.setSizeConstraint(QLayout.SetNoConstraint)
        outer.setContentsMargins(6, 6, 6, 6)
        shell = self.shell = GlassDockShell(self)
        outer.addWidget(shell)

        self.body_box = QBoxLayout(QBoxLayout.TopToBottom, shell)
        self.body_box.setContentsMargins(16, 12, 16, 12)
        self.body_box.setSpacing(10)

        self.header = QBoxLayout(QBoxLayout.LeftToRight)
        self.header.setSpacing(9)

        self.mark = DockMarkWidget(self)
        self.header.addWidget(self.mark, 0, Qt.AlignCenter)

        self.copy_panel = QWidget()
        copy = QVBoxLayout(self.copy_panel)
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(1)
        self.title_lbl = QLabel('Lecture Studio')
        self.title_lbl.setObjectName('dockTitle')
        self.status = QLabel('● Ready when you are')
        self.status.setObjectName('dockStatus')
        copy.addWidget(self.title_lbl)
        copy.addWidget(self.status)
        self.header.addWidget(self.copy_panel, 1)

        self.compact_pill_label = QLabel('Studio')
        self.compact_pill_label.setObjectName('dockPillTitle')
        self.compact_pill_label.hide()
        self.header.addWidget(self.compact_pill_label, 0, Qt.AlignCenter)

        self.status_badge = QLabel('● Ready')
        self.status_badge.setObjectName('dockStatusBadge')
        self.status_badge.hide()
        self.header.addWidget(self.status_badge, 0, Qt.AlignCenter)

        self.meter = AudioLevelMeter()
        self.header.addWidget(self.meter, 0, Qt.AlignCenter)

        self.divider = QFrame()
        self.divider.setObjectName('dockDivider')
        self.divider.setFixedSize(1, 22)
        self.divider.hide()
        self.header.addWidget(self.divider, 0, Qt.AlignCenter)

        self.restore_button = QToolButton()
        self.restore_button.setObjectName('restoreStudio')
        self.restore_button.setText('')
        self.restore_button.setAccessibleName('Restore Lecture Studio')
        self.restore_button.setToolTip('Open Lecture Studio')
        self.restore_button.setCursor(Qt.PointingHandCursor)
        self.restore_button.setFixedSize(34, 34)
        self.restore_button.setIconSize(QSize(16, 16))
        self.restore_button.clicked.connect(self.restore_requested.emit)

        self.focus_panel = QFrame()
        self.focus_panel.setObjectName('dockFocusBar')
        focus_layout = self.focus_layout = QBoxLayout(QBoxLayout.LeftToRight, self.focus_panel)
        focus_layout.setContentsMargins(10, 5, 8, 5)
        focus_layout.setSpacing(8)
        self.focus_clock_label = QLabel('25:00')
        self.focus_clock_label.setObjectName('dockFocusClock')
        self.focus_meta_label = QLabel('Deep focus')
        self.focus_meta_label.setObjectName('dockFocusMeta')
        focus_layout.addWidget(self.focus_clock_label, 0, Qt.AlignCenter)
        focus_layout.addWidget(self.focus_meta_label, 1)
        self.focus_actions_widget = QWidget()
        actions_row = QHBoxLayout(self.focus_actions_widget)
        actions_row.setContentsMargins(0, 0, 0, 0)
        actions_row.setSpacing(4)
        self.focus_pause_btn = QToolButton()
        self.focus_pause_btn.setObjectName('dockMiniAction')
        self.focus_pause_btn.setFixedSize(24, 24)
        self.focus_pause_btn.setIconSize(QSize(13, 13))
        self.focus_pause_btn.setCursor(Qt.PointingHandCursor)
        self.focus_pause_btn.setToolTip('Pause focus timer')
        self.focus_pause_btn.setAccessibleName('Pause or resume focus timer')
        self.focus_pause_btn.clicked.connect(self.focus_toggle_requested.emit)
        self.focus_ambient_btn = QToolButton()
        self.focus_ambient_btn.setObjectName('dockMiniAction')
        self.focus_ambient_btn.setFixedSize(24, 24)
        self.focus_ambient_btn.setIconSize(QSize(13, 13))
        self.focus_ambient_btn.setCursor(Qt.PointingHandCursor)
        self.focus_ambient_btn.setToolTip('Toggle ambient focus audio')
        self.focus_ambient_btn.setAccessibleName('Toggle ambient focus audio')
        self.focus_ambient_btn.clicked.connect(self.ambient_toggle_requested.emit)
        actions_row.addWidget(self.focus_pause_btn)
        actions_row.addWidget(self.focus_ambient_btn)
        focus_layout.addWidget(self.focus_actions_widget, 0, Qt.AlignCenter)
        self.focus_panel.hide()

        self.links_panel = QWidget()
        links = self.links = QBoxLayout(QBoxLayout.LeftToRight, self.links_panel)
        links.setContentsMargins(0, 0, 0, 0)
        links.setSpacing(7)
        links.setAlignment(Qt.AlignCenter)
        self.portal_buttons = {}
        for name, slot in (
            ('Moodle', nu_links.open_moodle),
            ('Registrar', nu_links.open_registrar),
            ('MyNU', nu_links.open_my_nu),
            ('LibCal', nu_links.open_libcal),
        ):
            button = QToolButton()
            button.setObjectName('portalShortcut')
            button.setText(name)
            button.setAccessibleName('Open ' + name)
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setFixedSize(68, 54)
            button.setToolTip('Open ' + name)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(slot)
            links.addWidget(button, 0, Qt.AlignCenter)
            self.portal_buttons[name] = button

        self.body_box.addLayout(self.header)
        self.body_box.addWidget(self.focus_panel)
        self.body_box.addWidget(self.links_panel)
        # Keep restore_button available in header/body cleanly on mode switches
        self.header.addWidget(self.restore_button, 0, Qt.AlignCenter)

        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.apply_dock_theme()
        self.set_recording(False)
        self._apply_layout()

    @property
    def dock_style(self):
        return self._dock_style

    @property
    def icon_style(self):
        return self._icon_style

    def set_dock_style(self, style: str):
        if style not in {k for k, _, _ in DOCK_STYLES} or style == self._dock_style:
            return
        self._dock_style = style
        self.apply_dock_theme()
        self._transition_layout()

    def set_icon_style(self, style: str):
        if style not in {k for k, _, _ in DOCK_ICON_STYLES} or style == self._icon_style:
            return
        self._icon_style = style
        self.apply_dock_theme()

    def apply_dock_theme(self):
        pal = current_palette()
        foc = self._focus_state
        foc_paused = bool(foc.get('paused'))
        amb_on = bool(foc.get('ambient_playing'))
        status_col = pal['danger'] if self._recording else pal['muted']
        badge_bg = pal['danger_soft_rgba'] if self._recording else pal['accent_soft_rgba']
        badge_fg = pal['danger'] if self._recording else pal['accent']
        foc_bg = pal['warn_soft_rgba'] if (foc.get('active') and foc_paused) else pal['accent_soft_rgba']
        foc_clock_col = pal['warn'] if (foc.get('active') and foc_paused) else pal['accent']
        self.setStyleSheet(f'''
            QWidget {{ font-family: '{UI_FONT}'; color: {pal['text']}; background: transparent; }}
            QFrame#dockShell {{ background: transparent; border: none; }}
            QFrame#dockDivider {{ background: {pal['border_rgba']}; border: none; }}
            QFrame#dockFocusBar {{
                background: {foc_bg}; border: 1px solid {pal['accent_border_rgba']};
                border-radius: 13px;
            }}
            QLabel {{ background: transparent; border: none; }}
            QLabel#dockTitle {{ font-size: 13px; font-weight: 700; color: {pal['text']}; }}
            QLabel#dockPillTitle {{ font-size: 12px; font-weight: 700; color: {pal['text']}; padding-right: 4px; }}
            QLabel#dockPillTitle[focusActive="true"] {{
                font-family: '{MONO_FONT}'; font-size: 12px; font-weight: 700;
                color: {foc_clock_col}; padding-right: 2px;
            }}
            QLabel#dockFocusClock {{
                font-family: '{MONO_FONT}'; font-size: 12px; font-weight: 700;
                color: {foc_clock_col};
            }}
            QLabel#dockFocusMeta {{
                font-size: 11px; font-weight: 500; color: {pal['muted']};
            }}
            QLabel#dockStatus {{ font-size: 11px; color: {status_col}; font-weight: 500; }}
            QLabel#dockStatusBadge {{
                background: {badge_bg}; color: {badge_fg}; border: none;
                border-radius: 9px; padding: 3px 8px; font-size: 10px; font-weight: 700;
            }}
            QToolButton {{
                background: {pal['card_rgba']}; border: 1px solid {pal['border_rgba']};
                border-radius: 13px; color: {pal['muted']};
                padding: 4px 2px; font-size: 10px; font-weight: 600;
            }}
            QToolButton:hover {{
                background: {pal['card_hover_rgba']}; border-color: {pal['accent_border_rgba']};
                color: {pal['text']};
            }}
            QToolButton:pressed {{ background: {pal['selection']}; }}
            QToolButton:focus {{ border-color: {pal['accent']}; }}
            QToolButton#dockMiniAction {{
                background: {pal['card_rgba']}; border: 1px solid {pal['border_rgba']};
                border-radius: 8px; padding: 0px;
            }}
            QToolButton#dockMiniAction:hover {{
                background: {pal['card_hover_rgba']}; border-color: {pal['accent_border_rgba']};
            }}
            QToolButton#dockMiniAction[active="true"] {{
                background: {pal['accent_strong']}; border-color: {pal['accent_border_rgba']};
            }}
            QToolButton#restoreStudio {{
                background: {pal['accent_strong']}; color: {pal['accent_ink']};
                border: 1px solid {pal['accent_border_rgba']}; border-radius: 11px;
                padding: 0px;
            }}
            QToolButton#restoreStudio:hover {{
                background: {pal['accent_hover']}; border-color: {pal['accent_hover']};
            }}
            QToolButton#portalShortcut[capsule="true"] {{ border-radius: 19px; padding: 0px; }}
        ''')
        self._refresh_portal_icons()
        self.restore_button.setIcon(vector_icon('arrow_up_right', pal['accent_ink'], 16))
        self.focus_pause_btn.setIcon(_dock_mini_icon('play' if foc_paused else 'pause', pal['text'], 13))
        amb_col = pal['accent_ink'] if amb_on else pal['muted']
        self.focus_ambient_btn.setIcon(_dock_mini_icon('sound_on' if amb_on else 'sound_off', amb_col, 13))
        self.focus_ambient_btn.setProperty('active', amb_on)
        self.focus_ambient_btn.style().unpolish(self.focus_ambient_btn)
        self.focus_ambient_btn.style().polish(self.focus_ambient_btn)
        self.mark.update()
        self.meter.update()
        self.shell.update()

    def _refresh_portal_icons(self):
        pal = current_palette()
        is_capsule = (self._dock_style == 'capsule') and not self._vertical
        icon_px = 19 if is_capsule else 22
        for name, button in self.portal_buttons.items():
            button.setIcon(portal_icon(name, self._icon_style, icon_px, pal))
            button.setIconSize(QSize(icon_px, icon_px))

    def set_recording(self, active):
        changed = self._recording != active
        self._recording = active
        self.status.setText('● Recording · live audio' if active else '● Ready when you are')
        self.status_badge.setText('● Live' if active else '● Ready')
        self.meter.set_active(active)
        self.apply_dock_theme()
        self.shell.sync_recording_pulse(active)
        if changed and (self._compact or self._vertical or self._dock_style in ('capsule', 'compact')):
            self._transition_layout()

    def set_focus_state(self, state: dict):
        data = state if isinstance(state, dict) else {}
        prev = self._focus_state
        nxt = {
            'active': bool(data.get('active')),
            'running': bool(data.get('running')),
            'paused': bool(data.get('paused')),
            'subject': str(data.get('subject') or 'Focus'),
            'clock': str(data.get('clock') or '00:00'),
            'fraction': max(0.0, min(1.0, float(data.get('fraction') or 0.0))),
            'prayer_nudge': str(data.get('prayer_nudge') or ''),
            'ambient_mode': str(data.get('ambient_mode') or 'off'),
            'ambient_playing': bool(data.get('ambient_playing')),
        }
        if nxt == prev:
            return
        active_changed = prev.get('active') != nxt['active']
        theme_refresh = (
            prev.get('paused') != nxt['paused']
            or prev.get('ambient_playing') != nxt['ambient_playing']
            or active_changed
        )
        self._focus_state = nxt

        clock = nxt['clock'] or '00:00'
        self.focus_clock_label.setText(clock)
        subj = nxt['subject'][:18] + ('…' if len(nxt['subject']) > 18 else '')
        nudge = nxt['prayer_nudge']
        meta_parts = [p for p in (('Paused' if nxt['paused'] else subj), (f'☾ {nudge}' if nudge else '')) if p]
        self.focus_meta_label.setText(' · '.join(meta_parts))
        self.focus_pause_btn.setToolTip('Resume focus timer' if nxt['paused'] else 'Pause focus timer')
        amb_label = nxt['ambient_mode'].capitalize() if nxt['ambient_playing'] else 'Off'
        self.focus_ambient_btn.setToolTip(f'Ambient focus audio: {amb_label} (click to toggle)')

        if self._compact and nxt['active'] and not self._recording:
            self.compact_pill_label.setText(clock)

        if theme_refresh:
            self.apply_dock_theme()
        else:
            self.mark.update()

        if active_changed:
            self._transition_layout()

    def _desired_size(self):
        rec = self._recording
        foc = bool(self._focus_state.get('active'))
        if self._compact:
            if rec:
                return QSize(68, 178) if self._vertical else QSize(178, 68)
            if foc:
                return QSize(68, 96) if self._vertical else QSize(134, 56)
            if self._dock_style == 'capsule' and not self._vertical:
                return QSize(128, 56)
            return QSize(68, 68)

        if self._vertical:
            foc_h = 74 if foc else 0
            if self._dock_style == 'capsule':
                return QSize(76 if foc else 72, (434 if rec else 334) + foc_h)
            if self._dock_style == 'compact':
                return QSize(84, (444 if rec else 344) + foc_h)
            return QSize(88, (456 if rec else 356) + foc_h)

        if self._dock_style == 'capsule':
            return QSize((468 if rec else 366) + (136 if foc else 0), 66)
        if self._dock_style == 'compact':
            return QSize(376 if rec else 318, (166 if rec else 132) + (42 if foc else 0))
        return QSize(392 if rec else 348, 148 + (42 if foc else 0))

    def _apply_layout(self):
        column = self._vertical
        compact = self._compact
        style = self._dock_style
        is_capsule = style == 'capsule'
        is_compact_style = style == 'compact'
        foc = bool(self._focus_state.get('active'))

        # Re-order body_box cleanly: inline capsule vs two-row velvet/compact
        for w in (self.focus_panel, self.links_panel, self.restore_button):
            self.body_box.removeWidget(w)
            self.header.removeWidget(w)

        if compact:
            self.body_box.setDirection(QBoxLayout.TopToBottom)
            self.header.setDirection(QBoxLayout.TopToBottom if column else QBoxLayout.LeftToRight)
            show_focus_pill = foc and not self._recording
            show_capsule_pill = is_capsule and not column and not self._recording
            show_pill_txt = show_focus_pill or show_capsule_pill

            if not self._recording and not show_pill_txt:
                # Pure 68x68 minimized Halo Orb (56x56 inner shell -> centered 48x48 orb)
                self.body_box.setContentsMargins(0, 0, 0, 0)
                self.header.setContentsMargins(0, 0, 0, 0)
                self.body_box.setSpacing(0)
                self.header.setSpacing(0)
                self.body_box.setAlignment(Qt.AlignCenter)
                self.header.setAlignment(Qt.AlignCenter)
                self.mark.configure(48, circular=True, halo=True)
            else:
                if column:
                    self.body_box.setContentsMargins(6, 8, 6, 8)
                else:
                    self.body_box.setContentsMargins(9, 6, 11, 6)
                self.header.setContentsMargins(0, 0, 0, 0)
                self.body_box.setSpacing(0)
                self.header.setSpacing(6 if column else 7)
                self.body_box.setAlignment(Qt.AlignCenter)
                self.header.setAlignment(Qt.AlignCenter)
                mark_sz = 38 if show_focus_pill else 34
                self.mark.configure(mark_sz, circular=True, halo=(show_focus_pill or not is_capsule and not self._recording))

            self.copy_panel.hide()
            self.compact_pill_label.setText(self._focus_state.get('clock') or 'Focus' if show_focus_pill else 'Studio')
            self.compact_pill_label.setProperty('focusActive', show_focus_pill)
            self.compact_pill_label.style().unpolish(self.compact_pill_label)
            self.compact_pill_label.style().polish(self.compact_pill_label)
            self.compact_pill_label.setVisible(show_pill_txt)
            self.focus_panel.hide()
            self.status_badge.hide()
            self.divider.hide()
            self.links_panel.hide()
            self.restore_button.hide()
            self.header.setStretch(1, 0)
            self.meter.set_vertical(column)
            self.header.addWidget(self.restore_button)
            self.body_box.addWidget(self.focus_panel)
            self.body_box.addWidget(self.links_panel)

        elif column:
            # Left / Right edge vertical rail across all 3 styles
            self.body_box.setAlignment(Qt.Alignment())
            self.header.setAlignment(Qt.Alignment())
            self.header.setContentsMargins(0, 0, 0, 0)
            self.body_box.setDirection(QBoxLayout.TopToBottom)
            self.header.setDirection(QBoxLayout.TopToBottom)
            self.links.setDirection(QBoxLayout.TopToBottom)
            self.focus_layout.setDirection(QBoxLayout.TopToBottom)
            self.focus_layout.setContentsMargins(5, 6, 5, 6)
            self.focus_layout.setSpacing(5)
            self.body_box.setContentsMargins(10, 11, 10, 11)
            self.body_box.setSpacing(8)
            self.header.setSpacing(8)
            self.mark.configure(36, circular=is_capsule, halo=False)
            self.copy_panel.hide()
            self.compact_pill_label.hide()
            self.focus_meta_label.hide()
            self.focus_panel.setVisible(foc)
            self.status_badge.hide()
            self.divider.hide()
            self.links_panel.show()
            self.restore_button.show()
            self.restore_button.setFixedSize(40 if is_capsule else 34, 34)
            self.header.setStretch(1, 0)
            self.meter.set_vertical(True)
            for btn in self.portal_buttons.values():
                btn.setProperty('capsule', is_capsule)
                btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
                btn.setFixedSize(38, 38) if is_capsule else btn.setFixedSize(46, 46)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            self.header.addWidget(self.restore_button, 0, Qt.AlignCenter)
            self.body_box.addWidget(self.focus_panel)
            self.body_box.addWidget(self.links_panel)

        elif is_capsule:
            # Ultra-Slim Single-Row Horizontal Capsule
            self.body_box.setAlignment(Qt.Alignment())
            self.header.setAlignment(Qt.Alignment())
            self.header.setContentsMargins(0, 0, 0, 0)
            self.body_box.setDirection(QBoxLayout.LeftToRight)
            self.header.setDirection(QBoxLayout.LeftToRight)
            self.links.setDirection(QBoxLayout.LeftToRight)
            self.focus_layout.setDirection(QBoxLayout.LeftToRight)
            self.focus_layout.setContentsMargins(8, 4, 6, 4)
            self.focus_layout.setSpacing(6)
            self.body_box.setContentsMargins(12, 8, 12, 8)
            self.body_box.setSpacing(8)
            self.header.setSpacing(8)
            self.mark.configure(34, circular=True, halo=False)
            self.copy_panel.show()
            self.title_lbl.setText('Studio')
            self.status.setText('● Rec' if self._recording else '● Ready')
            self.compact_pill_label.hide()
            self.focus_meta_label.hide()
            self.focus_panel.setVisible(foc)
            self.status_badge.hide()
            self.divider.setFixedSize(1, 24)
            self.divider.show()
            self.links_panel.show()
            self.restore_button.show()
            self.restore_button.setFixedSize(34, 34)
            self.header.setStretch(1, 0)
            self.meter.set_vertical(False)
            for btn in self.portal_buttons.values():
                btn.setProperty('capsule', True)
                btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
                btn.setFixedSize(38, 38)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            self.body_box.addWidget(self.focus_panel, 0, Qt.AlignCenter)
            self.body_box.addWidget(self.links_panel)
            self.body_box.addWidget(self.restore_button, 0, Qt.AlignCenter)

        else:
            # Two-tier Horizontal: Velvet (labeled 68x54) OR Compact (status badge + icon-only 46x46)
            self.body_box.setAlignment(Qt.Alignment())
            self.header.setAlignment(Qt.Alignment())
            self.header.setContentsMargins(0, 0, 0, 0)
            self.body_box.setDirection(QBoxLayout.TopToBottom)
            self.header.setDirection(QBoxLayout.LeftToRight)
            self.links.setDirection(QBoxLayout.LeftToRight)
            self.focus_layout.setDirection(QBoxLayout.LeftToRight)
            self.focus_layout.setContentsMargins(10, 5, 8, 5)
            self.focus_layout.setSpacing(8)
            self.body_box.setContentsMargins(14 if is_compact_style else 16, 11, 14 if is_compact_style else 16, 12)
            self.body_box.setSpacing(8 if foc else 10)
            self.header.setSpacing(9)
            self.mark.configure(30 if is_compact_style else 36, circular=False, halo=False)
            self.copy_panel.show()
            self.title_lbl.setText('Lecture Studio')
            self.status.setText('● Recording · live audio' if self._recording else '● Ready when you are')
            self.status.setVisible(not is_compact_style)
            self.compact_pill_label.hide()
            self.focus_meta_label.show()
            self.focus_panel.setVisible(foc)
            self.status_badge.setVisible(is_compact_style)
            self.divider.hide()
            self.links_panel.show()
            self.restore_button.show()
            self.restore_button.setFixedSize(28 if is_compact_style else 34, 28 if is_compact_style else 34)
            self.header.setStretch(1, 1)
            self.meter.set_vertical(False)
            for btn in self.portal_buttons.values():
                btn.setProperty('capsule', False)
                btn.setToolButtonStyle(Qt.ToolButtonIconOnly if is_compact_style else Qt.ToolButtonTextUnderIcon)
                btn.setFixedSize(46, 46) if is_compact_style else btn.setFixedSize(68, 54)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            self.header.addWidget(self.restore_button, 0, Qt.AlignCenter)
            self.body_box.addWidget(self.focus_panel)
            self.body_box.addWidget(self.links_panel)

        self._refresh_portal_icons()
        self.shell.update()
        self.setToolTip('Click to expand · Drag to move' if compact else 'Drag to move')

    def _screen_area(self):
        screen = QApplication.screenAt(self.geometry().center()) or self.screen() or QApplication.primaryScreen()
        return screen.availableGeometry()

    @classmethod
    def edge_for(cls, rect, area):
        """Side edges win over top/bottom when both are within reach."""
        left, right = abs(rect.left() - area.left()), abs(area.right() - rect.right())
        top, bottom = abs(rect.top() - area.top()), abs(area.bottom() - rect.bottom())
        if min(left, right) <= cls.EDGE_DISTANCE:
            return 'left' if left <= right else 'right'
        if min(top, bottom) <= cls.EDGE_DISTANCE:
            return 'top' if top <= bottom else 'bottom'
        return None

    def _target_rect(self, old, size, area):
        x = old.center().x() - size.width() // 2
        y = old.center().y() - size.height() // 2
        if abs(old.left() - area.left()) <= self.EDGE_DISTANCE:
            x = old.left()
        elif abs(area.right() - old.right()) <= self.EDGE_DISTANCE:
            x = old.right() - size.width() + 1
        if abs(old.top() - area.top()) <= self.EDGE_DISTANCE:
            y = old.top()
        elif abs(area.bottom() - old.bottom()) <= self.EDGE_DISTANCE:
            y = old.bottom() - size.height() + 1
        x = max(area.left(), min(x, area.right() - size.width() + 1))
        y = max(area.top(), min(y, area.bottom() - size.height() + 1))
        return QRect(x, y, size.width(), size.height())

    def _transition_layout(self, adapt_edge=False):
        old = self.geometry()
        area = self._screen_area()
        if adapt_edge:
            edge = self.edge_for(old, area)
            self._vertical = edge in ('left', 'right')
            if edge == 'left':
                old.moveLeft(area.left() + self.EDGE_GAP)
            elif edge == 'right':
                old.moveRight(area.right() - self.EDGE_GAP)
            if abs(old.top() - area.top()) <= self.EDGE_DISTANCE:
                old.moveTop(area.top() + self.EDGE_GAP)
            elif abs(area.bottom() - old.bottom()) <= self.EDGE_DISTANCE:
                old.moveBottom(area.bottom() - self.EDGE_GAP)
        self._apply_layout()
        target = self._target_rect(old, self._desired_size(), area)

        def remember():
            self._saved_geometry = QRect(target)
            self._saved_position = target.topLeft()

        if self.isVisible():
            self._animate(target, 1.0, 230, QEasingCurve.OutCubic, remember)
        else:
            self.setGeometry(target)
            remember()

    def _arm_collapse(self):
        if (self.isVisible() and not self._compact and not self._closing
                and self._drag_offset is None):
            self._collapse_timer.start()

    def _collapse_if_away(self):
        if (self._closing or self._compact or not self.isVisible()
                or self._drag_offset is not None
                or self.geometry().contains(QCursor.pos())):
            return
        self._compact = True
        self._transition_layout()

    def expand(self):
        if not self._compact or self._closing:
            return
        self._compact = False
        self._transition_layout()
        self._arm_collapse()

    def enterEvent(self, event):
        self._collapse_timer.stop()
        self.shell.animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._arm_collapse()
        self.shell.animate_hover(0.0)
        super().leaveEvent(event)

    def _stop_animation(self):
        if self._animation:
            self._animation.stop()
            self._animation.deleteLater()
            self._animation = None

    def _animate(self, target, opacity, duration, easing, after=None):
        self._stop_animation()
        group = QParallelAnimationGroup(self)
        for prop, start, end in ((b'geometry', self.geometry(), target),
                                 (b'windowOpacity', self.windowOpacity(), opacity)):
            animation = QPropertyAnimation(self, prop, group)
            animation.setDuration(duration)
            animation.setStartValue(start)
            animation.setEndValue(end)
            animation.setEasingCurve(easing)
            group.addAnimation(animation)

        def complete():
            self._animation = None
            if after:
                after()
            group.deleteLater()

        group.finished.connect(complete)
        self._animation = group
        group.start()

    def present(self, screen=None):
        self._stop_animation()
        self._collapse_timer.stop()
        self._closing = False
        self._compact = False
        self.setEnabled(True)
        self.apply_dock_theme()
        screen = screen or QApplication.primaryScreen()
        area = screen.availableGeometry()
        point = self._saved_position
        size = self._desired_size()
        x = point.x() if point else area.center().x() - size.width() // 2
        y = point.y() if point else area.top() + 28
        old = QRect(self._saved_geometry) if self._saved_geometry else QRect(x, y, size.width(), size.height())
        self._vertical = self.edge_for(old, area) in ('left', 'right')
        self._apply_layout()
        target = self._target_rect(old, self._desired_size(), area)
        self.setGeometry(target.adjusted(12, -12, -12, -24))
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.shell.sync_recording_pulse(self._recording)
        self._animate(target, 1.0, 320, QEasingCurve.OutBack, self._arm_collapse)

    def dismiss_animated(self, after):
        if self._closing:
            return
        if not self.isVisible():
            after()
            return
        self._closing = True
        self._collapse_timer.stop()
        self._saved_position = self.pos()
        self._saved_geometry = self.geometry()
        self.setEnabled(False)
        target = self.geometry().adjusted(8, -16, -8, -24)

        def done():
            self.hide_immediately()
            after()

        self._animate(target, 0.0, 230, QEasingCurve.InCubic, done)

    def hide_immediately(self):
        self._collapse_timer.stop()
        self.shell.sync_recording_pulse(False)
        self._stop_animation()
        self.hide()
        self._closing = False
        self.setWindowOpacity(1.0)

    def reject(self):
        self.restore_requested.emit()

    def closeEvent(self, event):
        event.ignore()
        self.restore_requested.emit()

    def mousePressEvent(self, event):
        can_drag = (
            self._compact
            or self._dock_style == 'capsule'
            or event.pos().y() < (175 if self._vertical else 78)
        )
        if event.button() == Qt.LeftButton and not self._closing and can_drag:
            self._stop_animation()
            self._collapse_timer.stop()
            self.resize(self._desired_size())
            self.setWindowOpacity(1.0)
            self._drag_offset = event.globalPos() - self.pos()
            self._press_position = event.globalPos()
            self._dragged = False
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            if (event.globalPos() - self._press_position).manhattanLength() >= QApplication.startDragDistance():
                self._dragged = True
            if self._dragged:
                self.move(event.globalPos() - self._drag_offset)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_offset is not None:
            self._drag_offset = None
            if self._dragged:
                self._transition_layout(adapt_edge=True)
            elif self._compact:
                self.expand()
            self._saved_position = self.pos()
            self._arm_collapse()
        super().mouseReleaseEvent(event)
