"""Pre-prayer wudu reminders and Calm Glass desktop toast notification."""
from dataclasses import dataclass
import datetime as dt
import json
import math
from pathlib import Path

from PyQt5.QtCore import (QAbstractAnimation, QEasingCurve, QParallelAnimationGroup,
                          QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer,
                          QVariantAnimation, pyqtSignal)
from PyQt5.QtGui import (QColor, QCursor, QLinearGradient, QPainter, QPainterPath,
                         QPen, QRadialGradient)
from PyQt5.QtWidgets import (QApplication, QDialog, QFrame, QGraphicsDropShadowEffect,
                             QHBoxLayout, QLabel, QLayout, QPushButton, QVBoxLayout,
                             QWidget)

from annie.gui.design import UI_FONT, current_palette, vector_icon
from annie.prayer_times import NAMES, PRAYERS
from annie.secure_storage import atomic_write


PRAYER_PREP_SUBTITLES = {
    'Fajr': 'Самое время сделать омовение и спокойно встретить утренний намаз',
    'Dhuhr': 'Сделай короткую паузу, обнови омовение и подготовься к Зухру',
    'Asr': 'Сделай омовение — скоро время Асра, не пропусти намаз',
    'Maghrib': 'Завершай текущие дела — скоро закат, пора сделать омовение',
    'Isha': 'Спокойно заверши дела и сделай омовение перед ночным намазом',
}


@dataclass(frozen=True)
class PrayerReminder:
    key: str
    prayer_name: str
    russian_name: str
    prayer_time: dt.datetime
    minutes_left: int
    title: str
    subtitle: str


def find_due_prayer_reminder(cache_data, now=None, lead_minutes=10, notified_keys=()):
    """Return the earliest upcoming obligatory prayer within lead_minutes."""
    if not cache_data or not isinstance(cache_data, dict):
        return None
    lead = max(1, int(lead_minutes or 10))
    now_dt = now or dt.datetime.now(dt.timezone.utc)
    if now_dt.utcoffset() is None:
        now_dt = now_dt.astimezone()
    notified = set(notified_keys or ())

    best = None
    for day in cache_data.get('days', ()):
        day_iso = str(day.get('date') or '')
        times = day.get('times') or {}
        for pname in PRAYERS:
            raw_ts = times.get(pname)
            if not raw_ts:
                continue
            try:
                when = dt.datetime.fromisoformat(raw_ts)
            except (TypeError, ValueError):
                continue
            if when.utcoffset() is None:
                continue
            key = f'{day_iso or when.date().isoformat()}:{pname}'
            if key in notified:
                continue
            mins_until = (when.astimezone(dt.timezone.utc) - now_dt.astimezone(dt.timezone.utc)).total_seconds() / 60.0
            if 0 < mins_until <= lead:
                if best is None or when < best[0]:
                    best = (when, key, pname, max(1, math.ceil(mins_until)))

    if best is None:
        return None
    when, key, pname, mins_left = best
    ru_name = NAMES.get(pname, pname)
    title_map = {
        'Fajr': f'До Фаджра осталось {mins_left} мин · {when:%H:%M}',
        'Dhuhr': f'До Зухра осталось {mins_left} мин · {when:%H:%M}',
        'Asr': f'До Асра осталось {mins_left} мин · {when:%H:%M}',
        'Maghrib': f'До Магриба осталось {mins_left} мин · {when:%H:%M}',
        'Isha': f'До Иша осталось {mins_left} мин · {when:%H:%M}',
    }
    title = title_map.get(pname, f'До намаза {ru_name} осталось {mins_left} мин · {when:%H:%M}')
    subtitle = PRAYER_PREP_SUBTITLES.get(pname, 'Самое время сделать омовение и подготовиться к намазу')
    return PrayerReminder(
        key=key,
        prayer_name=pname,
        russian_name=ru_name,
        prayer_time=when,
        minutes_left=mins_left,
        title=title,
        subtitle=subtitle,
    )


class PrayerReminderStateStore:
    """Persist today's sent prayer reminder keys cleanly so restarts never repeat them."""

    def __init__(self, path):
        self.path = Path(path)

    @staticmethod
    def _today(now=None):
        current = now or dt.datetime.now().astimezone()
        return current.date().isoformat()

    def notified_today(self, now=None):
        today = self._today(now)
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if data.get('date') == today and isinstance(data.get('notified'), list):
                return set(str(x) for x in data['notified'])
        except (OSError, ValueError, TypeError):
            pass
        return set()

    def mark_notified(self, key: str, now=None):
        today = self._today(now)
        items = self.notified_today(now)
        items.add(str(key))
        try:
            atomic_write(
                self.path,
                json.dumps({'date': today, 'notified': sorted(items)}, ensure_ascii=False, indent=2).encode('utf-8'),
            )
        except OSError:
            pass


class GlassPrayerToastShell(QFrame):
    """Calm Glass backdrop with violet aurora glow and shrinking lifetime progress bar."""

    def __init__(self, popup):
        super().__init__(popup)
        self._popup = popup
        self.setObjectName('prayerToastShell')

    def paintEvent(self, _event):
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        if rect.width() <= 2 or rect.height() <= 2:
            return

        path = QPainterPath()
        path.addRoundedRect(rect, 22.0, 22.0)

        c0, c1, c2 = pal['bg_grad']
        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        alpha = 248 if pal['light'] else 238
        for stop, hx in ((0.0, c0), (0.55, c1), (1.0, c2)):
            col = QColor(hx)
            col.setAlpha(alpha)
            bg.setColorAt(stop, col)
        p.fillPath(path, bg)

        p.save()
        p.setClipPath(path)
        p_col = QColor(pal['prayer'])
        glow = QRadialGradient(QPointF(rect.left() + 42.0, rect.center().y()), rect.width() * 0.45)
        p_col.setAlpha(58 if pal['light'] else 74)
        glow.setColorAt(0.0, p_col)
        zero = QColor(p_col)
        zero.setAlpha(0)
        glow.setColorAt(1.0, zero)
        p.fillRect(rect, glow)

        # Bottom countdown strip showing remaining toast visibility
        frac = max(0.0, min(1.0, getattr(self._popup, '_life_fraction', 1.0)))
        if frac > 0.0:
            bar_w = max(0.0, (rect.width() - 36.0) * frac)
            bar_col = QColor(pal['prayer'])
            bar_col.setAlpha(185)
            p.setPen(Qt.NoPen)
            p.setBrush(bar_col)
            p.drawRoundedRect(QRectF(rect.left() + 18.0, rect.bottom() - 4.0, bar_w, 2.5), 1.25, 1.25)
        p.restore()

        p.setPen(QPen(QColor(pal['border_hi']), 1.25))
        p.drawPath(path)


class PrayerReminderPopup(QDialog):
    """Floating Calm Glass wudu/prayer reminder popup with spring entrance."""

    open_prayer_requested = pyqtSignal()
    dismissed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._final_size = (520, 108)
        self.resize(*self._final_size)
        self._animation = None
        self._life_anim = None
        self._life_fraction = 1.0
        self._target_geometry = QRect()
        self._closing = False
        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.setInterval(45000)
        self._auto_hide_timer.timeout.connect(self.dismiss_animated)

        self.shell = GlassPrayerToastShell(self)
        shadow = QGraphicsDropShadowEffect(self.shell)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 150))
        self.shell.setGraphicsEffect(shadow)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 6, 8, 10)
        outer.setSizeConstraint(QLayout.SetNoConstraint)
        outer.addWidget(self.shell)

        row = QHBoxLayout(self.shell)
        row.setContentsMargins(15, 12, 12, 14)
        row.setSpacing(12)

        self.icon_badge = QLabel()
        self.icon_badge.setObjectName('prayerToastBadge')
        self.icon_badge.setAlignment(Qt.AlignCenter)
        self.icon_badge.setFixedSize(42, 42)
        row.addWidget(self.icon_badge, 0, Qt.AlignCenter)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(2)
        self.eyebrow_label = QLabel('НАПОМИНАНИЕ О НАМАЗЕ')
        self.eyebrow_label.setObjectName('prayerToastEyebrow')
        self.title_label = QLabel('Скоро время намаза')
        self.title_label.setObjectName('prayerToastTitle')
        self.subtitle_label = QLabel('Сделай омовение заранее')
        self.subtitle_label.setObjectName('prayerToastSub')
        self.subtitle_label.setWordWrap(True)
        copy.addWidget(self.eyebrow_label)
        copy.addWidget(self.title_label)
        copy.addWidget(self.subtitle_label)
        row.addLayout(copy, 1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.open_btn = QPushButton('Намаз')
        self.open_btn.setObjectName('prayerToastOpen')
        self.open_btn.setFixedHeight(32)
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.clicked.connect(self._open_prayer_widget)
        actions.addWidget(self.open_btn)

        self.ok_btn = QPushButton('Хорошо')
        self.ok_btn.setObjectName('prayerToastOk')
        self.ok_btn.setFixedHeight(32)
        self.ok_btn.setCursor(Qt.PointingHandCursor)
        self.ok_btn.clicked.connect(lambda: self.dismiss_animated())
        actions.addWidget(self.ok_btn)

        self.close_button = QPushButton('×')
        self.close_button.setObjectName('prayerToastClose')
        self.close_button.setFixedSize(26, 26)
        self.close_button.setCursor(Qt.PointingHandCursor)
        self.close_button.clicked.connect(lambda: self.dismiss_animated())
        actions.addWidget(self.close_button)
        row.addLayout(actions)

        self.apply_theme()

    def apply_theme(self):
        pal = current_palette()
        self.setStyleSheet(f'''
            QLabel {{ background: transparent; border: none; }}
            QLabel#prayerToastBadge {{
                background: {pal['prayer_soft_rgba']};
                border: 1px solid {pal['border_hi_rgba']};
                border-radius: 21px;
            }}
            QLabel#prayerToastEyebrow {{
                color: {pal['prayer']};
                font-family: '{UI_FONT}'; font-size: 9px; font-weight: 700; letter-spacing: 1.1px;
            }}
            QLabel#prayerToastTitle {{
                color: {pal['text']};
                font-family: '{UI_FONT}'; font-size: 13px; font-weight: 700;
            }}
            QLabel#prayerToastSub {{
                color: {pal['muted']};
                font-family: '{UI_FONT}'; font-size: 11px;
            }}
            QPushButton#prayerToastOpen {{
                background: {pal['card_rgba']}; color: {pal['text']};
                border: 1px solid {pal['border_rgba']}; border-radius: 10px;
                padding: 4px 10px; font-size: 11px; font-weight: 600;
            }}
            QPushButton#prayerToastOpen:hover {{
                background: {pal['card_hover_rgba']}; border-color: {pal['border_hi_rgba']};
            }}
            QPushButton#prayerToastOk {{
                background: {pal['accent_strong']}; color: {pal['accent_ink']};
                border: 1px solid {pal['accent_border_rgba']}; border-radius: 10px;
                padding: 4px 12px; font-size: 11px; font-weight: 700;
            }}
            QPushButton#prayerToastOk:hover {{
                background: {pal['accent_hover']};
            }}
            QPushButton#prayerToastClose {{
                background: transparent; color: {pal['muted']}; border: none;
                border-radius: 13px; font-size: 15px; padding: 0;
            }}
            QPushButton#prayerToastClose:hover {{
                background: {pal['card_hover_rgba']}; color: {pal['text']};
            }}
        ''')
        self.icon_badge.setPixmap(vector_icon('crescent', pal['prayer'], 22).pixmap(22, 22))
        self.shell.update()

    def _open_prayer_widget(self):
        self.dismiss_animated(after=self.open_prayer_requested.emit)

    def _stop_animation(self):
        if self._animation is not None:
            self._animation.stop()
            self._animation.deleteLater()
            self._animation = None
        if self._life_anim is not None:
            self._life_anim.stop()
            self._life_anim.deleteLater()
            self._life_anim = None

    def _animate(self, start_rect, end_rect, start_opacity, end_opacity, duration, easing, finished):
        self._stop_animation()
        self.setGeometry(start_rect)
        self.setWindowOpacity(start_opacity)

        motion = QPropertyAnimation(self, b'geometry')
        motion.setDuration(duration)
        motion.setStartValue(start_rect)
        motion.setEndValue(end_rect)
        motion.setEasingCurve(easing)

        fade = QPropertyAnimation(self, b'windowOpacity')
        fade.setDuration(max(140, int(duration * 0.72)))
        fade.setStartValue(start_opacity)
        fade.setEndValue(end_opacity)
        fade.setEasingCurve(QEasingCurve.OutCubic if end_opacity > start_opacity else QEasingCurve.InCubic)

        group = QParallelAnimationGroup(self)
        group.addAnimation(motion)
        group.addAnimation(fade)
        group.finished.connect(finished)
        group.finished.connect(group.deleteLater)
        self._animation = group
        group.start(QAbstractAnimation.KeepWhenStopped)

    def present(self, reminder: PrayerReminder):
        self.apply_theme()
        self._closing = False
        self._life_fraction = 1.0
        self.title_label.setText(reminder.title)
        self.subtitle_label.setText(reminder.subtitle)
        for btn in (self.open_btn, self.ok_btn, self.close_button):
            btn.setEnabled(True)

        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        fw, fh = self._final_size
        if screen:
            area = screen.availableGeometry()
            cx = area.center().x()
            self._target_geometry = QRect(cx - fw // 2, area.top() + 28, fw, fh)
            start_rect = QRect(cx - 190, area.top() - 48, 380, 62)
        else:
            self._target_geometry = QRect(0, 28, fw, fh)
            start_rect = QRect(70, -48, 380, 62)

        self.setGeometry(start_rect)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._animate(start_rect, self._target_geometry, 0.0, 1.0, 260, QEasingCurve.OutCubic, self._finish_present)

    def _finish_present(self):
        self.setGeometry(self._target_geometry)
        self.setWindowOpacity(1.0)
        self._animation = None
        if not self.testAttribute(Qt.WA_DontShowOnScreen):
            life = QVariantAnimation(self)
            life.setDuration(self._auto_hide_timer.interval())
            life.setStartValue(1.0)
            life.setEndValue(0.0)
            life.valueChanged.connect(lambda v: (setattr(self, '_life_fraction', float(v)), self.shell.update()))
            self._life_anim = life
            life.start(QAbstractAnimation.DeleteWhenStopped)
        self._auto_hide_timer.start()

    def enterEvent(self, event):
        self._auto_hide_timer.stop()
        if self._life_anim is not None:
            self._life_anim.pause()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.isVisible() and not self._closing:
            self._auto_hide_timer.start()
            if self._life_anim is not None:
                self._life_anim.resume()
        super().leaveEvent(event)

    def dismiss_animated(self, after=None):
        self._auto_hide_timer.stop()
        if not self.isVisible():
            if after:
                after()
            return
        if self._closing:
            return
        self._closing = True
        for btn in (self.open_btn, self.ok_btn, self.close_button):
            btn.setEnabled(False)
        cur = self.geometry()
        end_rect = QRect(cur.center().x() - 175, cur.y() - 58, 350, 52)

        def complete():
            self.hide()
            self.setWindowOpacity(1.0)
            self._closing = False
            self._animation = None
            self.dismissed.emit()
            if after:
                after()

        self._animate(cur, end_rect, max(0.0, self.windowOpacity()), 0.0, 250, QEasingCurve.InCubic, complete)

    def hide_immediately(self):
        self._auto_hide_timer.stop()
        self._stop_animation()
        self._closing = False
        self.setWindowOpacity(1.0)
        self.hide()
