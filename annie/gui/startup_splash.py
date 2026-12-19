"""Calm Glass animated startup splash with 'Say Bismillah to start your day'."""
import datetime as dt
import math

from PyQt5.QtCore import (QAbstractAnimation, QEasingCurve, QParallelAnimationGroup,
                          QPointF, QPropertyAnimation, QRect, QRectF, QVariantAnimation,
                          Qt, pyqtSignal)
from PyQt5.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath,
                         QPen, QRadialGradient)
from PyQt5.QtWidgets import QApplication, QDialog

from annie.gui.design import UI_FONT, current_palette, studio_icon


def _calm_ease_out(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - t) ** 3


def _back_ease_out(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def _startup_subtitle() -> str:
    now = dt.datetime.now().astimezone()
    base = now.strftime('%A, %d %B')
    try:
        from annie.paths import DATA_DIR
        from annie.prayer_times import NAMES, PrayerStore, next_prayer
        store = PrayerStore(DATA_DIR)
        cache = store.cache(store.settings())
        upcoming = next_prayer(cache, now) if cache else None
        if upcoming:
            when, name = upcoming
            return f'{base} · Next: {NAMES.get(name, name)} {when:%H:%M} · Calm focus'
    except Exception:
        pass
    return f'{base} · Local-first calm study workspace'


class BismillahSplash(QDialog):
    """Frameless Calm Glass greeting shown before entering Lecture Studio."""

    finished_splash = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Lecture Studio')
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(540, 310)
        self._phase = 0.0
        self._subtitle = _startup_subtitle()
        self._icon_pm = studio_icon().pixmap(64, 64)
        self._on_finished = None
        self._done = False
        self._closing = False
        self._timeline = None
        self._enter_anim = None
        self._exit_anim = None

    def play(self, on_finished=None, duration_ms: int = 2000):
        self._on_finished = on_finished
        self._done = False
        self._closing = False
        self._phase = 0.0

        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 1280, 800)
        target = QRect(
            area.center().x() - self.width() // 2,
            area.center().y() - self.height() // 2,
            self.width(),
            self.height(),
        )
        start = target.translated(0, 16)
        self.setGeometry(start)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()

        enter = QParallelAnimationGroup(self)
        fade_in = QPropertyAnimation(self, b'windowOpacity', enter)
        fade_in.setDuration(360)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.OutCubic)
        glide_in = QPropertyAnimation(self, b'geometry', enter)
        glide_in.setDuration(420)
        glide_in.setStartValue(start)
        glide_in.setEndValue(target)
        glide_in.setEasingCurve(QEasingCurve.OutCubic)
        enter.addAnimation(fade_in)
        enter.addAnimation(glide_in)
        self._enter_anim = enter
        enter.finished.connect(lambda: setattr(self, '_enter_anim', None))
        enter.start(QAbstractAnimation.DeleteWhenStopped)

        timeline = QVariantAnimation(self)
        timeline.setDuration(max(250, int(duration_ms)))
        timeline.setStartValue(0.0)
        timeline.setEndValue(1.0)
        timeline.setEasingCurve(QEasingCurve.Linear)
        timeline.valueChanged.connect(self._set_phase)
        timeline.finished.connect(self.dismiss_now)
        self._timeline = timeline
        timeline.start(QAbstractAnimation.DeleteWhenStopped)

    def _set_phase(self, value):
        self._phase = float(value)
        self.update()

    def dismiss_now(self):
        if self._closing or self._done:
            return
        self._closing = True
        if self._timeline is not None:
            try:
                self._timeline.stop()
            except RuntimeError:
                pass
            self._timeline = None
        if self._enter_anim is not None:
            try:
                self._enter_anim.stop()
            except RuntimeError:
                pass
            self._enter_anim = None

        cur_geo = self.geometry()
        end_geo = cur_geo.translated(0, -10)
        exit_grp = QParallelAnimationGroup(self)
        fade_out = QPropertyAnimation(self, b'windowOpacity', exit_grp)
        fade_out.setDuration(260)
        fade_out.setStartValue(max(0.0, self.windowOpacity()))
        fade_out.setEndValue(0.0)
        fade_out.setEasingCurve(QEasingCurve.InCubic)
        lift = QPropertyAnimation(self, b'geometry', exit_grp)
        lift.setDuration(260)
        lift.setStartValue(cur_geo)
        lift.setEndValue(end_geo)
        lift.setEasingCurve(QEasingCurve.InCubic)
        exit_grp.addAnimation(fade_out)
        exit_grp.addAnimation(lift)
        self._exit_anim = exit_grp
        exit_grp.finished.connect(self._complete)
        exit_grp.start(QAbstractAnimation.DeleteWhenStopped)

    def _complete(self):
        if self._done:
            return
        self._done = True
        self._exit_anim = None
        self.hide()
        cb = self._on_finished
        self._on_finished = None
        self.finished_splash.emit()
        if cb is not None:
            cb()

    def mousePressEvent(self, event):
        self.dismiss_now()
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        self.dismiss_now()
        super().keyPressEvent(event)

    def paintEvent(self, _event):
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        rect = QRectF(self.rect()).adjusted(10.0, 10.0, -10.0, -10.0)

        # Subtle soft drop glow behind glass card
        for expand, alpha in ((8.0, 26), (4.0, 44)):
            sh_path = QPainterPath()
            sh_path.addRoundedRect(rect.adjusted(-expand, -expand + 3, expand, expand + 3), 30.0, 30.0)
            p.fillPath(sh_path, QColor(0, 0, 0, alpha))

        card_path = QPainterPath()
        card_path.addRoundedRect(rect, 28.0, 28.0)

        c0, c1, c2 = pal['bg_grad']
        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg_alpha = 250 if pal['light'] else 244
        for stop, hx in ((0.0, c0), (0.55, c1), (1.0, c2)):
            col = QColor(hx)
            col.setAlpha(bg_alpha)
            bg.setColorAt(stop, col)
        p.fillPath(card_path, bg)

        # Gently drifting aurora radial glows
        p.save()
        p.setClipPath(card_path)
        drift = math.sin(self._phase * math.pi)
        tl = pal['glow_tl']
        g1 = QRadialGradient(
            QPointF(rect.left() + rect.width() * (0.20 + 0.08 * drift), rect.top() + rect.height() * 0.22),
            rect.width() * 0.62,
        )
        g1.setColorAt(0.0, QColor(tl[0], tl[1], tl[2], min(115, int(tl[3] * 1.45))))
        g1.setColorAt(1.0, QColor(tl[0], tl[1], tl[2], 0))
        p.fillRect(rect, g1)

        br = pal['glow_br']
        g2 = QRadialGradient(
            QPointF(rect.left() + rect.width() * (0.82 - 0.07 * drift), rect.top() + rect.height() * 0.80),
            rect.width() * 0.58,
        )
        g2.setColorAt(0.0, QColor(br[0], br[1], br[2], min(95, int(br[3] * 1.4))))
        g2.setColorAt(1.0, QColor(br[0], br[1], br[2], 0))
        p.fillRect(rect, g2)

        # Top inner specular sheen
        sheen = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + 36))
        sheen.setColorAt(0.0, QColor(255, 255, 255, 42 if pal['light'] else 26))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 36), sheen)
        p.restore()

        p.setPen(QPen(QColor(pal['border_hi']), 1.3))
        p.drawPath(card_path)

        # Center-top Lecture Studio squircle icon with breathing aurora halo
        cx = rect.center().x()
        icon_cy = rect.top() + 68.0
        halo_r = 46.0 + 6.0 * math.sin(self._phase * math.pi * 1.5)
        halo = QRadialGradient(QPointF(cx, icon_cy), halo_r)
        ac = QColor(pal['accent'])
        ac.setAlpha(72)
        halo.setColorAt(0.0, ac)
        ac_zero = QColor(pal['accent'])
        ac_zero.setAlpha(0)
        halo.setColorAt(1.0, ac_zero)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, icon_cy), halo_r, halo_r)

        icon_scale = 0.78 + 0.22 * _back_ease_out(min(1.0, self._phase / 0.34))
        icon_size = 58.0 * icon_scale
        p.save()
        p.setOpacity(min(1.0, self._phase / 0.22 + 0.35))
        p.drawPixmap(QRectF(cx - icon_size / 2.0, icon_cy - icon_size / 2.0, icon_size, icon_size),
                     self._icon_pm, QRectF(self._icon_pm.rect()))
        p.restore()

        # Arabic Bismillah line + main English greeting with staggered upward entrance
        text_t = _calm_ease_out(min(1.0, max(0.0, (self._phase - 0.04) / 0.36)))
        y_off = (1.0 - text_t) * 10.0

        p.save()
        p.setOpacity(0.25 + 0.75 * text_t)
        p.setPen(QColor(pal['accent']))
        p.setFont(QFont(UI_FONT, 14, QFont.DemiBold))
        p.drawText(QRectF(rect.left() + 28, rect.top() + 112 + y_off, rect.width() - 56, 28),
                   Qt.AlignCenter, 'بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ')

        p.setPen(QColor(pal['text']))
        p.setFont(QFont(UI_FONT, 18, QFont.Bold))
        p.drawText(QRectF(rect.left() + 28, rect.top() + 144 + y_off, rect.width() - 56, 36),
                   Qt.AlignCenter, 'Say Bismillah to start your day')

        sub_t = _calm_ease_out(min(1.0, max(0.0, (self._phase - 0.14) / 0.36)))
        p.setOpacity(0.2 + 0.8 * sub_t)
        p.setPen(QColor(pal['muted']))
        p.setFont(QFont(UI_FONT, 10))
        p.drawText(QRectF(rect.left() + 36, rect.top() + 186 + y_off * 0.6, rect.width() - 72, 24),
                   Qt.AlignCenter, self._subtitle)
        p.restore()

        # Luminous gradient progress pill + subtle skip hint
        bar_w = rect.width() - 120.0
        bar_rect = QRectF(cx - bar_w / 2.0, rect.bottom() - 52.0, bar_w, 4.0)
        track_col = QColor(pal['border_hi'])
        track_col.setAlpha(90)
        p.setPen(Qt.NoPen)
        p.setBrush(track_col)
        p.drawRoundedRect(bar_rect, 2.0, 2.0)

        fill_w = max(8.0, bar_w * _calm_ease_out(min(1.0, self._phase * 1.04)))
        fill_rect = QRectF(bar_rect.left(), bar_rect.top(), fill_w, 4.0)
        prog_grad = QLinearGradient(fill_rect.topLeft(), fill_rect.topRight())
        prog_grad.setColorAt(0.0, QColor(pal['prayer']))
        prog_grad.setColorAt(1.0, QColor(pal['accent']))
        p.setBrush(prog_grad)
        p.drawRoundedRect(fill_rect, 2.0, 2.0)

        hint_col = QColor(pal['muted'])
        hint_col.setAlpha(155)
        p.setPen(hint_col)
        p.setFont(QFont(UI_FONT, 8))
        p.drawText(QRectF(rect.left() + 32, rect.bottom() - 36.0, rect.width() - 64, 18),
                   Qt.AlignCenter, 'Click or press any key to enter Lecture Studio')
