"""Smooth, leak-safe Qt5 UI transition and micro-interaction helpers."""
from PyQt5.QtCore import (QAbstractAnimation, QEasingCurve, QParallelAnimationGroup,
                          QPropertyAnimation, QRectF, QVariantAnimation, Qt, pyqtSignal)
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QFrame, QGraphicsOpacityEffect


def animations_enabled(widget) -> bool:
    """Disable transient GPU/opacity effects during headless/offscreen tests."""
    if widget is None:
        return False
    if widget.testAttribute(Qt.WA_DontShowOnScreen):
        return False
    win = widget.window()
    if win is not None and win.testAttribute(Qt.WA_DontShowOnScreen):
        return False
    return True


def _clear_opacity_effect(widget):
    try:
        if widget is not None:
            widget.setGraphicsEffect(None)
            widget._fade_anim = None
    except RuntimeError:
        pass


def fade_in_widget(widget, duration: int = 140, start_opacity: float = 0.65):
    """Gently fade a freshly revealed widget to full opacity without retaining effects."""
    if not animations_enabled(widget) or not widget.isVisible():
        return
    prev = getattr(widget, '_fade_anim', None)
    if prev is not None:
        try:
            prev.stop()
        except RuntimeError:
            pass
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(start_opacity)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b'opacity', widget)
    anim.setDuration(max(60, int(duration)))
    anim.setStartValue(float(start_opacity))
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    widget._fade_anim = anim

    def cleanup():
        _clear_opacity_effect(widget)

    anim.finished.connect(cleanup)
    anim.start(QAbstractAnimation.DeleteWhenStopped)


def animate_width(widget, target_width: int, duration: int = 210, on_done=None):
    """Smoothly transition a sidebar or collapsible drawer between minimum/maximum widths."""
    target = max(0, int(target_width))
    prev = getattr(widget, '_width_anim', None)
    if prev is not None:
        try:
            prev.stop()
        except RuntimeError:
            pass
        widget._width_anim = None
    if not animations_enabled(widget) or not widget.isVisible():
        widget.setMinimumWidth(target)
        widget.setMaximumWidth(target)
        if on_done:
            on_done()
        return
    start_w = max(widget.minimumWidth(), min(widget.maximumWidth(), widget.width()))
    if start_w == target:
        if on_done:
            on_done()
        return
    group = QParallelAnimationGroup(widget)
    for prop in (b'minimumWidth', b'maximumWidth'):
        anim = QPropertyAnimation(widget, prop, group)
        anim.setDuration(max(80, int(duration)))
        anim.setStartValue(start_w)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        group.addAnimation(anim)
    widget._width_anim = group

    def finish():
        try:
            widget._width_anim = None
        except RuntimeError:
            pass
        if on_done:
            on_done()

    group.finished.connect(finish)
    group.start(QAbstractAnimation.DeleteWhenStopped)


def animate_progress(bar, target_value: int, duration: int = 220):
    """Smoothly interpolate a QProgressBar value."""
    clamped = max(bar.minimum(), min(bar.maximum(), int(target_value)))
    prev = getattr(bar, '_progress_anim', None)
    if prev is not None:
        try:
            prev.stop()
        except RuntimeError:
            pass
        bar._progress_anim = None
    if not animations_enabled(bar) or not bar.isVisible() or bar.value() == clamped:
        bar.setValue(clamped)
        return
    anim = QVariantAnimation(bar)
    anim.setDuration(max(80, int(duration)))
    anim.setStartValue(bar.value())
    anim.setEndValue(clamped)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.valueChanged.connect(lambda val: bar.setValue(int(val)))
    anim.finished.connect(lambda: setattr(bar, '_progress_anim', None))
    bar._progress_anim = anim
    anim.start(QAbstractAnimation.DeleteWhenStopped)


def pulse_flip(widget, duration: int = 160):
    """Micro-pulse when flipping a flashcard preview."""
    fade_in_widget(widget, duration=duration, start_opacity=0.42)


def animate_height(widget, target_height: int, duration: int = 200, on_done=None):
    """Smoothly expand or collapse a panel height using OutCubic easing."""
    target = max(0, int(target_height))
    prev = getattr(widget, '_height_anim', None)
    if prev is not None:
        try:
            prev.stop()
        except RuntimeError:
            pass
        widget._height_anim = None
    if not animations_enabled(widget) or not widget.isVisible():
        widget.setMinimumHeight(target)
        widget.setMaximumHeight(target)
        if on_done:
            on_done()
        return
    start_h = max(0, widget.height())
    if start_h == target:
        widget.setMinimumHeight(target)
        widget.setMaximumHeight(target)
        if on_done:
            on_done()
        return
    group = QParallelAnimationGroup(widget)
    for prop in (b'minimumHeight', b'maximumHeight'):
        anim = QPropertyAnimation(widget, prop, group)
        anim.setDuration(max(80, int(duration)))
        anim.setStartValue(start_h)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        group.addAnimation(anim)
    widget._height_anim = group

    def finish():
        try:
            widget._height_anim = None
        except RuntimeError:
            pass
        if on_done:
            on_done()

    group.finished.connect(finish)
    group.start(QAbstractAnimation.DeleteWhenStopped)


def animate_dialog_in(dialog, duration: int = 180, offset_y: int = -10):
    """Snappy opacity + vertical glide entrance for dialogs and modals."""
    if not animations_enabled(dialog) or getattr(dialog, '_anim_in_done', False):
        return
    dialog._anim_in_done = True
    target = dialog.geometry()
    start = target.translated(0, offset_y)
    dialog.setGeometry(start)
    dialog.setWindowOpacity(0.0)
    grp = QParallelAnimationGroup(dialog)
    fade = QPropertyAnimation(dialog, b'windowOpacity', grp)
    fade.setDuration(max(80, int(duration)))
    fade.setStartValue(0.0)
    fade.setEndValue(1.0)
    fade.setEasingCurve(QEasingCurve.OutCubic)
    glide = QPropertyAnimation(dialog, b'geometry', grp)
    glide.setDuration(max(80, int(duration)))
    glide.setStartValue(start)
    glide.setEndValue(target)
    glide.setEasingCurve(QEasingCurve.OutCubic)
    grp.addAnimation(fade)
    grp.addAnimation(glide)
    dialog._open_anim = grp
    grp.finished.connect(lambda: setattr(dialog, '_open_anim', None) if getattr(dialog, '_open_anim', None) is grp else None)
    grp.start(QAbstractAnimation.DeleteWhenStopped)


class GlassInteractiveFrame(QFrame):
    """Calm Glass card with smooth 150ms OutCubic hover lift and optional click signal."""

    clicked = pyqtSignal()
    double_clicked = pyqtSignal()

    def __init__(self, parent=None, *, clickable: bool = False, radius: float = 14.0):
        super().__init__(parent)
        self._clickable = bool(clickable)
        self._radius = float(radius)
        self._hover_t = 0.0
        self._hover_anim = None
        if self._clickable:
            self.setCursor(Qt.PointingHandCursor)

    def _animate_hover(self, target: float):
        if self._hover_anim is not None:
            try:
                self._hover_anim.stop()
            except RuntimeError:
                pass
            self._hover_anim = None
        if not animations_enabled(self) or not self.isVisible():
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

    def enterEvent(self, event):
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._clickable and event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self._clickable and event.button() == Qt.LeftButton:
            self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._hover_t <= 0.01:
            return
        from annie.gui.design import current_palette
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        fill = QColor(255, 255, 255, int((24 if pal['light'] else 11) * self._hover_t))
        p.fillPath(path, fill)
        rim = QColor(pal['border_hi'])
        rim.setAlpha(int(170 * self._hover_t))
        p.setPen(QPen(rim, 1.0))
        p.drawPath(path)
