"""
Elite Annie — Modern Academic Workspace
Crafted with the clean, elegant design system of elitenuet.xyz (Tailwind & Shadcn aesthetic).
Ultra-clean, distraction-free, spacious UI for university lectures and study.
"""
from collections import Counter
from copy import deepcopy
import os
import sys
import webbrowser
import datetime
from html import escape
from pathlib import Path
import re
import math
import uuid
from threading import Event
from time import monotonic
from typing import Optional, List, Dict

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextEdit, QCheckBox,
    QComboBox, QFrame, QWidget, QSizePolicy, QApplication, QLineEdit,
    QFileDialog, QMessageBox, QStackedWidget, QSplitter, QListWidget, QListWidgetItem,
    QTimeEdit, QDateEdit, QScrollArea, QMenu, QBoxLayout, QShortcut,
    QInputDialog, QProgressBar, QStyle, QStyledItemDelegate
)
from annie.gui.animations import (GlassInteractiveFrame, animate_height, animate_width,
                                  animations_enabled, fade_in_widget, pulse_flip)
from annie.gui.design import (STUDIO_THEME_LABELS, StudioShellSurface, apply_theme,
                              current_palette, current_theme_name, label, role,
                              set_studio_theme, studio_icon, vector_icon)
from annie.gui.lecture_library import (LectureDetails, LectureLibrary, SpeakerPanel, TranscriptBookmarks,
                                       TranscriptNavigator, TranscriptTools, playback_time, timestamp)
from annie.gui.studio_pages import (FloatingDockSettingsCard, NotificationsAndIntroCard,
                                    SettingsOverviewGrid, StudioCommands, StudioHome, ThemePickerCard)
from annie.lecture_archive import library_entries, load_transcript, save_lecture
from annie.paths import DATA_DIR

from PyQt5.QtCore import (
    QAbstractAnimation, QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, QVariantAnimation, Qt, pyqtSignal,
    QTimer, QRectF, QDate, QTime, QThread, QEvent, QSize,
)
from PyQt5.QtGui import (QTextCursor, QTextBlockFormat, QTextCharFormat, QFont, QPainter, QColor,
                         QLinearGradient, QBrush, QPen, QPainterPath, QKeySequence)

# ─────────────────────────────────────────────────────────────
#  Calm Glass 2.0 Theme & Command Palette Helpers
# ─────────────────────────────────────────────────────────────
from annie.gui.design import UI_FONT

LECTURE_PAGES = (0, 1, 2)
HOME_PAGE = 13
LECTURE_TOOLS_PAGE = 14
SETTINGS_PAGE = 15
FLASHCARDS_PAGE = 16
STUDENT_HUB_PAGE = 17


class CommandPaletteDelegate(QStyledItemDelegate):
    """Paints Calm Glass command palette rows with left title and right hint."""
    def sizeHint(self, option, index):
        sz = super().sizeHint(option, index)
        return QSize(sz.width(), 40)

    def paint(self, painter, option, index):
        pal = current_palette()
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(option.rect).adjusted(2, 2, -2, -2)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        if selected or hovered:
            bg = QColor(pal['accent'])
            bg.setAlpha(44 if selected else 22)
            path = QPainterPath()
            path.addRoundedRect(rect, 10.0, 10.0)
            painter.fillPath(path, bg)
            if selected:
                bd = QColor(pal['accent'])
                bd.setAlpha(110)
                painter.setPen(QPen(bd, 1.0))
                painter.drawPath(path)

        data = index.data(Qt.UserRole) or (index.data(Qt.DisplayRole) or '', '')
        title, hint = data[0], data[1]
        hint_w = min(170.0, rect.width() * 0.36)
        title_rect = QRectF(rect.left() + 12, rect.top(), max(60.0, rect.width() - hint_w - 22), rect.height())
        hint_rect = QRectF(rect.right() - hint_w - 12, rect.top(), hint_w, rect.height())

        painter.setPen(QColor(pal['text']))
        painter.setFont(QFont(UI_FONT, 9, QFont.DemiBold))
        elided_title = painter.fontMetrics().elidedText(title, Qt.ElideRight, int(title_rect.width()))
        painter.drawText(title_rect, Qt.AlignVCenter | Qt.AlignLeft, elided_title)

        painter.setPen(QColor(pal['accent'] if selected else pal['muted']))
        painter.setFont(QFont(UI_FONT, 8, QFont.Medium))
        painter.drawText(hint_rect, Qt.AlignVCenter | Qt.AlignRight, hint)
        painter.restore()


class CommandPaletteDialog(QDialog):
    """Frameless Calm Glass Ctrl+K launcher for Studio screens, lectures, actions, and themes."""
    def __init__(self, actions, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Command palette')
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(560)
        self._actions = list(actions)
        self._filtered = list(actions)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        self._surface = QWidget()
        layout = QVBoxLayout(self._surface)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top = QWidget()
        top_row = QHBoxLayout(top)
        top_row.setContentsMargins(14, 10, 12, 10)
        top_row.setSpacing(10)
        self._search_icon = QLabel()
        self._search_icon.setFixedSize(18, 18)
        top_row.addWidget(self._search_icon)

        self.query = QLineEdit()
        self.query.setPlaceholderText('Jump to screen, lecture, deadline, recording, theme…')
        self.query.setStyleSheet('QLineEdit { background: transparent; border: none; padding: 4px 0; font-size: 13px; }')
        self.query.textChanged.connect(self._filter)
        self.query.returnPressed.connect(self._run_selected)
        self.query.installEventFilter(self)
        top_row.addWidget(self.query, 1)

        esc_btn = role(QPushButton('Esc'), 'quiet')
        esc_btn.setFixedHeight(26)
        esc_btn.clicked.connect(self.reject)
        top_row.addWidget(esc_btn)
        layout.addWidget(top)

        div = role(QFrame(), 'sidebarDivider')
        div.setFixedHeight(1)
        layout.addWidget(div)

        self.results = QListWidget()
        self.results.setMinimumHeight(250)
        self.results.setMaximumHeight(340)
        self.results.setFrameShape(QFrame.NoFrame)
        pal = current_palette()
        self.results.setStyleSheet(
            f'QListWidget {{ background: transparent; border: none; padding: 6px; outline: none; }}'
            f'QScrollBar:vertical {{ width: 5px; background: transparent; margin: 4px 2px 4px 0; }}'
            f'QScrollBar::handle:vertical {{ background: {pal["border_hi_rgba"]}; border-radius: 2px; min-height: 24px; }}'
            f'QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}'
            f'QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}'
        )
        self.results.setItemDelegate(CommandPaletteDelegate(self.results))
        self.results.itemActivated.connect(lambda _item: self._run_selected())
        self.results.itemClicked.connect(lambda _item: self._run_selected())
        layout.addWidget(self.results, 1)
        outer.addWidget(self._surface)

        pal = current_palette()
        self._search_icon.setPixmap(vector_icon('search', pal['accent'], 18).pixmap(18, 18))
        self._filter('')
        if parent is not None and parent.isVisible():
            geo = parent.geometry()
            self.adjustSize()
            x = geo.center().x() - self.width() // 2
            y = geo.top() + max(48, int(geo.height() * 0.12))
            self.move(x, y)
        self._open_anim = None

    def showEvent(self, event):
        super().showEvent(event)
        if self.testAttribute(Qt.WA_DontShowOnScreen) or (self.parent() and self.parent().testAttribute(Qt.WA_DontShowOnScreen)):
            return
        target = self.geometry()
        start = target.translated(0, -10)
        self.setGeometry(start)
        self.setWindowOpacity(0.0)
        grp = QParallelAnimationGroup(self)
        fade = QPropertyAnimation(self, b'windowOpacity', grp)
        fade.setDuration(160)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        glide = QPropertyAnimation(self, b'geometry', grp)
        glide.setDuration(170)
        glide.setStartValue(start)
        glide.setEndValue(target)
        glide.setEasingCurve(QEasingCurve.OutCubic)
        grp.addAnimation(fade)
        grp.addAnimation(glide)
        self._open_anim = grp
        grp.finished.connect(lambda: setattr(self, '_open_anim', None))
        grp.start(QAbstractAnimation.DeleteWhenStopped)

    def paintEvent(self, event):
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        bg = QColor(pal['surface'])
        bg.setAlpha(246 if pal['light'] else 238)
        path = QPainterPath()
        path.addRoundedRect(rect, 16.0, 16.0)
        p.fillPath(path, bg)
        p.setPen(QPen(QColor(pal['border_hi']), 1.4))
        p.drawPath(path)

    def eventFilter(self, watched, event):
        if watched is self.query and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Down and self.results.count():
                self.results.setCurrentRow((self.results.currentRow() + 1) % self.results.count())
                return True
            if event.key() == Qt.Key_Up and self.results.count():
                self.results.setCurrentRow((self.results.currentRow() - 1) % self.results.count())
                return True
            if event.key() == Qt.Key_Escape:
                self.reject()
                return True
        return super().eventFilter(watched, event)

    def _filter(self, text):
        q = text.strip().casefold()
        self.results.clear()
        self._filtered = [
            entry for entry in self._actions
            if not q or q in entry[0].casefold() or q in entry[1].casefold()
        ]
        for title, hint, _fn in self._filtered:
            item = QListWidgetItem(f'{title}   ·   {hint}')
            item.setData(Qt.UserRole, (title, hint))
            self.results.addItem(item)
        if self._filtered:
            self.results.setCurrentRow(0)

    def _run_selected(self):
        row = self.results.currentRow()
        if 0 <= row < len(self._filtered):
            callback = self._filtered[row][2]
            self.accept()
            callback()


class AutoStatusLabel(QLabel):
    """QLabel whose text updates notify the parent status banner automatically."""

    def __init__(self, on_change=None, parent=None):
        super().__init__(parent)
        self._on_change = on_change

    def setText(self, text):
        super().setText(text)
        if callable(self._on_change):
            self._on_change()


class TranscriptCardDelegate(QStyledItemDelegate):
    """Paints HTML Calm Glass transcript passage cards for the Lectures split view."""

    def sizeHint(self, option, index):
        data = index.data(Qt.UserRole) or {}
        text = str(data.get('text') or '')
        w = max(220, int(option.rect.width()) - 32 if option.rect.width() > 60 else 360)
        fm = option.fontMetrics
        rect = fm.boundingRect(0, 0, w, 2000, Qt.TextWordWrap | Qt.AlignLeft, text)
        return QSize(w, max(62, rect.height() + 42))

    def paint(self, painter, option, index):
        pal = current_palette()
        data = index.data(Qt.UserRole) or {}
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(option.rect).adjusted(2, 3, -2, -3)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        active_play = bool(data.get('active'))

        path = QPainterPath()
        path.addRoundedRect(rect, 12.0, 12.0)
        if active_play or selected:
            bg = QColor(pal['accent'])
            bg.setAlpha(42 if pal['light'] else 44)
            bd = QColor(pal['accent'])
            bd.setAlpha(155)
        elif hovered:
            bg = QColor(255, 255, 255, 240 if pal['light'] else 20)
            bd = QColor(pal['border_hi'])
        else:
            bg = QColor(255, 255, 255, 210 if pal['light'] else 11)
            bd = QColor(pal['border'])
            bd.setAlpha(140)
        painter.fillPath(path, bg)
        painter.setPen(QPen(bd, 1.15 if (active_play or selected) else 1.0))
        painter.drawPath(path)

        time_txt = f"▶ {data.get('time', '00:00')}"
        speaker_txt = str(data.get('speaker') or '')
        bookmark_txt = str(data.get('bookmark') or '')
        body_txt = str(data.get('text') or '')

        top_y = rect.top() + 8
        painter.setFont(QFont(UI_FONT, 8, QFont.Bold))
        painter.setPen(QColor(pal['accent']))
        tm_w = painter.fontMetrics().horizontalAdvance(time_txt) + 4
        painter.drawText(QRectF(rect.left() + 11, top_y, tm_w, 18), Qt.AlignVCenter | Qt.AlignLeft, time_txt)

        cur_x = rect.left() + 11 + tm_w + 6
        if speaker_txt:
            painter.setPen(QColor(pal['text']))
            painter.setFont(QFont(UI_FONT, 8, QFont.DemiBold))
            sp_w = min(150, painter.fontMetrics().horizontalAdvance(speaker_txt) + 4)
            painter.drawText(QRectF(cur_x, top_y, sp_w, 18), Qt.AlignVCenter | Qt.AlignLeft, speaker_txt)
            cur_x += sp_w + 6

        if bookmark_txt:
            b_label = f'⚑ {bookmark_txt}'[:20]
            painter.setFont(QFont(UI_FONT, 8, QFont.DemiBold))
            bw = painter.fontMetrics().horizontalAdvance(b_label) + 12
            brect = QRectF(cur_x, top_y + 1, bw, 16)
            bcol = QColor(pal['warn'])
            bcol.setAlpha(42)
            painter.setPen(Qt.NoPen)
            painter.setBrush(bcol)
            painter.drawRoundedRect(brect, 5.0, 5.0)
            painter.setPen(QColor(pal['warn']))
            painter.drawText(brect, Qt.AlignCenter, b_label)

        painter.setPen(QColor(pal['muted']))
        painter.setFont(QFont(UI_FONT, 8))
        painter.drawText(QRectF(rect.right() - 56, top_y, 46, 18), Qt.AlignVCenter | Qt.AlignRight, 'F2 Edit')

        body_rect = QRectF(rect.left() + 11, top_y + 22, max(40.0, rect.width() - 22), max(18.0, rect.height() - 34))
        painter.setPen(QColor(pal['text'] if (active_play or selected) else pal['muted']))
        painter.setFont(QFont(UI_FONT, 9))
        painter.drawText(body_rect, Qt.TextWordWrap | Qt.AlignTop | Qt.AlignLeft, body_txt)
        painter.restore()


class CommandSearchTrigger(QPushButton):
    """Topbar search pill with icon, muted label, animated hover rim, and Ctrl+K keycap badge."""
    def __init__(self, parent=None):
        super().__init__('', parent)
        self.setObjectName('cmdTrigger')
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName('Search lectures and commands (Ctrl+K)')
        self._hover_t = 0.0
        self._hover_anim = None

    def _animate_hover(self, target):
        if self._hover_anim is not None:
            self._hover_anim.stop()
            self._hover_anim = None
        if not animations_enabled(self) or not self.isVisible():
            self._hover_t = float(target)
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setDuration(140)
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

    def paintEvent(self, event):
        super().paintEvent(event)
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hover_t > 0.01:
            glow = QColor(pal['accent'])
            glow.setAlpha(int(120 * self._hover_t))
            p.setPen(QPen(glow, 1.1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8), 10.0, 10.0)
        h = self.height()
        icon_pm = vector_icon('search', pal['accent'] if self._hover_t > 0.4 else pal['muted'], 15).pixmap(15, 15)
        p.drawPixmap(11, (h - 15) // 2, icon_pm)

        key_w, key_h = 46, 20
        key_rect = QRectF(self.width() - key_w - 8, (h - key_h) / 2.0, key_w, key_h)
        k_bg = QColor(pal['surface'])
        k_bg.setAlpha(210)
        p.setPen(QPen(QColor(pal['border']), 1.0))
        p.setBrush(k_bg)
        p.drawRoundedRect(key_rect, 6.0, 6.0)
        p.setPen(QColor(pal['muted']))
        p.setFont(QFont(UI_FONT, 8, QFont.DemiBold))
        p.drawText(key_rect, Qt.AlignCenter, 'Ctrl K')

        text_rect = QRectF(32, 0, max(40.0, key_rect.left() - 38), h)
        p.setPen(QColor(pal['text'] if self._hover_t > 0.5 else pal['muted']))
        p.setFont(QFont(UI_FONT, 9))
        elided = p.fontMetrics().elidedText('Search lectures, transcripts, deadlines, commands…', Qt.ElideRight, int(text_rect.width()))
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, elided)


class NavItemButton(QPushButton):
    """Sidebar navigation item supporting a subtle hover glow and right-aligned count badge."""
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self._badge = ''
        self._hover_t = 0.0
        self._hover_anim = None

    def set_badge(self, text):
        text = str(text or '')
        if self._badge != text:
            self._badge = text
            self.update()

    def _animate_hover(self, target):
        if self._hover_anim is not None:
            self._hover_anim.stop()
            self._hover_anim = None
        if self.testAttribute(Qt.WA_DontShowOnScreen) or not self.isVisible():
            self._hover_t = target
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setDuration(140)
        anim.setStartValue(self._hover_t)
        anim.setEndValue(target)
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

    def paintEvent(self, event):
        pal = current_palette()
        if self._hover_t > 0.01 and not self.isChecked():
            gp = QPainter(self)
            gp.setRenderHint(QPainter.Antialiasing)
            col = QColor(pal['accent'])
            col.setAlpha(int(18 * self._hover_t))
            gp.setPen(Qt.NoPen)
            gp.setBrush(col)
            gp.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10.0, 10.0)
        super().paintEvent(event)
        if self.isChecked():
            ap = QPainter(self)
            ap.setRenderHint(QPainter.Antialiasing)
            ap.setPen(Qt.NoPen)
            ap.setBrush(QColor(pal['accent']))
            ap.drawRoundedRect(QRectF(3.0, 8.0, 3.0, max(8.0, self.height() - 16.0)), 1.5, 1.5)
        if not self._badge or self.width() < 120:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bw = max(20.0, len(self._badge) * 7.5 + 10.0)
        bh = 18.0
        rect = QRectF(self.width() - bw - 10.0, (self.height() - bh) / 2.0, bw, bh)
        bg = QColor(pal['accent_strong'] if self.isChecked() else pal['surface'])
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(rect, 6.0, 6.0)
        p.setPen(QColor(pal['accent_ink'] if self.isChecked() else pal['muted']))
        p.setFont(QFont(UI_FONT, 8, QFont.Bold))
        p.drawText(rect, Qt.AlignCenter, self._badge)


# ─────────────────────────────────────────────────────────────
#  Elite Minimalist Waveform Pill
# ─────────────────────────────────────────────────────────────
class EliteAudioWaveform(QWidget):
    level_changed = pyqtSignal(float, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(24)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._level = 0.0
        self._target_level = 0.0
        self._is_hearing = False
        self._bars = [0.06] * 14
        self._phase = 0.0
        self._active = False

        self._decay_timer = QTimer(self)
        self._decay_timer.timeout.connect(self._decay)
        self._decay_timer.start(40)

    def set_active(self, active: bool):
        self._active = active
        if not active:
            self._level = 0.0
            self._target_level = 0.0
            self._is_hearing = False
            self._bars = [0.06] * 14
        self.update()

    def update_audio_level(self, level: float, is_hearing: bool):
        if not self._active:
            return
        self._target_level = max(0.0, min(1.0, level))
        self._is_hearing = is_hearing
        self.level_changed.emit(self._target_level, is_hearing)

    def _decay(self):
        if not self._active:
            return
        self._level += (self._target_level - self._level) * 0.22
        self._target_level *= 0.9
        self._phase += 0.16
        for index, current in enumerate(self._bars):
            shape = 0.4 + 0.6 * abs(math.sin(self._phase + index * 0.72))
            target = max(0.05, self._level * shape) if self._is_hearing else 0.05
            self._bars[index] = current + (target - current) * 0.24
        self.update()

    def paintEvent(self, event):
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        if not self._active:
            p.setPen(QColor(pal['muted']))
            p.setFont(QFont(UI_FONT, 9))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, "···")
            return

        n = len(self._bars)
        spacing = w / n * 0.45
        bar_w = w / n - spacing
        start_x = 0.0
        cy = h / 2.0

        for i, bh_norm in enumerate(self._bars):
            bh = max(3.0, bh_norm * (h - 4.0))
            bx = start_x + i * (bar_w + spacing)
            by = cy - bh / 2.0

            if self._is_hearing:
                p.setBrush(QColor(pal['accent']))
            else:
                p.setBrush(QColor(pal['muted']))

            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(bx, by, bar_w, bh), 1.2, 1.2)

        p.setPen(QColor(pal['accent'] if self._is_hearing else pal['muted']))
        p.setFont(QFont(UI_FONT, 9, QFont.DemiBold))
        text_x = start_x + n * (bar_w + spacing) + 8.0
        p.drawText(QRectF(text_x, 0, w - text_x, h), Qt.AlignVCenter | Qt.AlignLeft,
                   f"● Recording ({int(self._level * 100)}%)" if self._is_hearing else "○ Listening...")


# ─────────────────────────────────────────────────────────────
#  Elite Quick-Add Modal Dialog
# ─────────────────────────────────────────────────────────────
class EliteAddClassModal(QDialog):
    event_added = pyqtSignal(str)

    def __init__(self, parent=None, default_date: Optional[datetime.date] = None):
        super().__init__(parent)
        self.setWindowTitle("Schedule Class")
        self.setFixedSize(460, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        header = label("Add Class to Schedule", "section")
        layout.addWidget(header)

        layout.addWidget(QLabel("Course Title:"))
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("e.g. CSCI 235 — Programming Languages")
        layout.addWidget(self.title_edit)

        dt_row = QHBoxLayout()
        dt_row.setSpacing(10)

        date_box = QVBoxLayout()
        date_box.addWidget(QLabel("Date:"))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        init_d = default_date or datetime.date.today()
        self.date_edit.setDate(QDate(init_d.year, init_d.month, init_d.day))
        date_box.addWidget(self.date_edit)
        dt_row.addLayout(date_box)

        time_box1 = QVBoxLayout()
        time_box1.addWidget(QLabel("Start:"))
        self.start_time = QTimeEdit()
        self.start_time.setTime(QTime.currentTime())
        time_box1.addWidget(self.start_time)
        dt_row.addLayout(time_box1)

        time_box2 = QVBoxLayout()
        time_box2.addWidget(QLabel("End:"))
        self.end_time = QTimeEdit()
        self.end_time.setTime(QTime.currentTime().addSecs(3600))
        time_box2.addWidget(self.end_time)
        dt_row.addLayout(time_box2)

        layout.addLayout(dt_row)

        layout.addWidget(QLabel("Room / Location:"))
        self.loc_edit = QLineEdit()
        self.loc_edit.setPlaceholderText("e.g. 7E.429 / 3E.221 / Online")
        layout.addWidget(self.loc_edit)

        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedHeight(38)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        save_btn = QPushButton("Save Class")
        save_btn.setFixedHeight(38)
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(save_btn)

        layout.addLayout(btn_row)

        role(save_btn, "primary")
        apply_theme(self)

    def _save(self):
        title = self.title_edit.text().strip()
        if not title:
            QMessageBox.warning(self, "Missing Title", "Please enter a course title.")
            return

        qdate = self.date_edit.date()
        qstart = self.start_time.time()
        qend = self.end_time.time()

        start_dt = datetime.datetime(qdate.year(), qdate.month(), qdate.day(), qstart.hour(), qstart.minute())
        end_dt = datetime.datetime(qdate.year(), qdate.month(), qdate.day(), qend.hour(), qend.minute())
        if end_dt <= start_dt:
            QMessageBox.warning(self, 'Invalid class time', 'End time must be later than start time.')
            self.end_time.setFocus()
            return

        loc = self.loc_edit.text().strip()

        try:
            from annie.calendar_service import create_event, is_connected
            if not is_connected():
                QMessageBox.warning(self, "Calendar Not Connected", "Google Calendar is not connected.")
                return

            ok, msg = create_event(summary=title, start_dt=start_dt, end_dt=end_dt, location=loc)
            if ok:
                self.event_added.emit(title)
                self.accept()
            else:
                QMessageBox.critical(self, "Error", msg)
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))


# ─────────────────────────────────────────────────────────────
#  Elite Weekly Timetable View
# ─────────────────────────────────────────────────────────────
from annie.gui.week_calendar import EliteTimetableView


# ─────────────────────────────────────────────────────────────
#  Thread-Safe Background Workers with Qt Signals
# ─────────────────────────────────────────────────────────────
class NoteFusionThread(QThread):
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, transcript: str, context: str, user_notes: str = "", template: str = "lecture"):
        super().__init__()
        self.transcript = transcript
        self.context = context
        self.user_notes = user_notes
        self.template = template

    def run(self):
        try:
            from annie.meeting import generate_ai_summary_sync
            res = generate_ai_summary_sync(self.transcript, self.context, self.template, user_notes=self.user_notes)
            self.finished.emit(res)
        except Exception as e:
            self.error.emit(str(e))


class AnkiGenThread(QThread):
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, content: str, context: str, user_notes: str = ""):
        super().__init__()
        self.content = content
        self.context = context
        self.user_notes = user_notes

    def run(self):
        try:
            from annie.meeting import generate_anki_flashcards
            res = generate_anki_flashcards(self.content, self.context, user_notes=self.user_notes)
            self.finished.emit(res)
        except Exception as e:
            self.error.emit(str(e))


class SlideVisionThread(QThread):
    finished = pyqtSignal(str, str)
    error = pyqtSignal(str)

    def __init__(self, img_path: str, context: str):
        super().__init__()
        self.img_path = img_path
        self.context = context

    def run(self):
        try:
            with open(self.img_path, "rb") as f:
                data = f.read()
            from annie.meeting import analyze_lecture_slide
            res = analyze_lecture_slide(data, course_context=self.context)
            self.finished.emit(self.img_path, res)
        except Exception as e:
            self.error.emit(str(e))


class PrepGuideThread(QThread):
    finished = pyqtSignal(str)
    error = pyqtSignal(str)
    status = pyqtSignal(str)

    def __init__(self, file_paths, assessment_type, context):
        super().__init__()
        self.file_paths = list(file_paths)
        self.assessment_type = assessment_type
        self.context = context

    def run(self):
        try:
            from annie.study_guide import generate_exam_prep_guide
            guide = generate_exam_prep_guide(
                self.file_paths,
                self.assessment_type,
                self.context,
                progress=self.status.emit,
            )
            self.finished.emit(guide)
        except Exception as exc:
            self.error.emit(str(exc))


class StudyChatThread(QThread):
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, prompt: str):
        super().__init__()
        self.prompt = prompt

    def run(self):
        try:
            from google import genai
            from annie.config import GEMINI_API_KEY, GEMINI_MODEL
            if not GEMINI_API_KEY:
                self.error.emit('Set up Gemini to send a question.')
                return
            client = genai.Client(api_key=GEMINI_API_KEY)
            active_models = [
                GEMINI_MODEL,
                "gemini-3.7-flash",
                "gemini-3.8-flash",
                "gemini-3.5-flash",
                "gemini-3.6-flash",
                "gemini-flash-latest",
                "gemini-3.1-flash-lite",
            ]
            for model_name in active_models:
                try:
                    res = client.models.generate_content(
                        model=model_name,
                        contents=f"You are Annie, an elite academic AI study tutor for a computer science and mathematics university student. Answer cleanly and accurately:\n\n{self.prompt}"
                    )
                    if res and res.text and res.text.strip():
                        self.finished.emit(res.text.strip())
                        return
                except Exception:
                    continue
            self.error.emit("Failed to generate response across all models.")
        except Exception as e:
            self.error.emit(str(e))


# ─────────────────────────────────────────────────────────────
#  Elite Main Workstation Window
# ─────────────────────────────────────────────────────────────
class SpeakerDetection(QThread):
    result = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, audio, model, count, parent=None):
        super().__init__(parent)
        self.audio, self.model, self.count = audio, model, count
        self.cancel_event = Event()

    def run(self):
        from annie.diarization import DiarizationError, diarize
        try:
            intervals = diarize(self.audio, model_path=self.model, speaker_count=self.count, stop=self.cancel_event)
            if not self.cancel_event.is_set():
                self.result.emit(intervals)
        except (DiarizationError, OSError, ValueError) as exc:
            self.error.emit(str(exc))


class ResponsiveComboBox(QComboBox):
    """Combobox that allows compact layout shrinking without locking min width to longest text."""
    def minimumSizeHint(self):
        sz = super().minimumSizeHint()
        sz.setWidth(min(sz.width(), 140))
        return sz


class StudioStack(QStackedWidget):
    """Keeps page switching independent of hidden page heights and smoothly fades transitions."""

    def minimumSizeHint(self):
        return QSize(0, 0)

    def setCurrentIndex(self, index):
        prev = self.currentIndex()
        super().setCurrentIndex(index)
        if prev != index and self.isVisible():
            fade_in_widget(self.currentWidget(), duration=130, start_opacity=0.65)

    def addScrollableWidget(self, page):
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        page.setObjectName('homeContent')
        scroll.viewport().setObjectName('homeContent')
        scroll.setWidget(page)
        return self.addWidget(scroll)


class StudioShellLayout(QVBoxLayout):
    def hasHeightForWidth(self):
        # Let the shell shrink to its minimum. Page content scrolls inside the
        # stack, independently of the preferred heights of the other pages.
        return False


class MeetingWindow(QDialog):
    settings_changed = pyqtSignal()
    meeting_state_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Annie · Lecture studio")
        self.setWindowIcon(studio_icon())
        # Enable full desktop resizing, Aero Snap (Win + Left Arrow), and minimize/maximize controls
        self.setWindowFlags(Qt.Window | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        self.setMinimumSize(640, 500)
        self.resize(1180, 820)
        self._is_pinned = False
        self._rail_collapsed = False
        self._last_transcript = ""
        self._transcript_segments = []
        self._lecture_source_name = 'Current lecture'
        self._lecture_date = None
        self._lecture = self._new_lecture('Untitled lecture')
        self._transcript_ranges = []
        self._open_lectures = {}
        self._speaker_job = None
        self._diarization_model = self._load_speaker_model()
        self._audio_setup = None
        self._lecture_timer = QTimer(self, singleShot=True, interval=650)
        self._lecture_timer.timeout.connect(self._save_active_lecture)
        self._recording = False
        self._recording_session = False
        self._capture_clock = None
        self._annotation_dialog = None
        from annie.gui.app_activity import ActivityController
        self._activity = ActivityController(DATA_DIR, self)
        self._last_lecture_page = 0
        self._jobs = set()
        self._mini_dock = None
        self._preview_splash = None
        self._preview_prayer_popup = None
        self._preview_event_prompt = None
        self._restore_maximized = False
        self._entrance_played = False
        self._window_animation = None
        self._geometry_animation = None
        self._job_timer = QTimer(self)
        self._job_timer.timeout.connect(self._reap_jobs)

        # Keep page height-for-width measurements inside the scroll viewport.
        # The native window can then retain its size when a page is switched.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        canvas = QScrollArea()
        canvas.setFrameShape(QFrame.NoFrame)
        canvas.setWidgetResizable(True)
        canvas.viewport().setAutoFillBackground(False)
        canvas.viewport().setObjectName('homeContent')
        self.shell_surface = shell = StudioShellSurface()
        canvas.setWidget(shell)
        outer.addWidget(canvas)
        self.studio_layout = layout = StudioShellLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Unified Calm Glass 2.0 Top Bar (56px exact HTML match)
        self.header_panel = role(QFrame(), "studioHeader")
        self.header_panel.setFixedHeight(56)
        header = QHBoxLayout(self.header_panel)
        header.setContentsMargins(14, 0, 14, 0)
        header.setSpacing(10)

        self.rail_toggle_btn = QPushButton("")
        self.rail_toggle_btn.setObjectName("studioUtilityButton")
        self.rail_toggle_btn.setFixedSize(32, 32)
        self.rail_toggle_btn.setToolTip("Collapse or expand sidebar")
        self.rail_toggle_btn.clicked.connect(self._toggle_sidebar_rail)
        header.addWidget(self.rail_toggle_btn)

        brand_mark = role(QLabel(), "brandMark")
        brand_mark.setPixmap(studio_icon().pixmap(30, 30))
        brand_mark.setScaledContents(True)
        brand_mark.setAlignment(Qt.AlignCenter)
        brand_mark.setFixedSize(30, 30)
        header.addWidget(brand_mark)

        heading = role(QLabel("Lecture Studio"), "studioTitle")
        header.addWidget(heading)
        self.local_badge = role(QLabel("● Local-first"), "localBadge")
        header.addWidget(self.local_badge)

        header.addStretch(1)

        self.cmd_trigger = CommandSearchTrigger()
        self.cmd_trigger.setMinimumWidth(240)
        self.cmd_trigger.setMaximumWidth(400)
        self.cmd_trigger.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cmd_trigger.setFixedHeight(36)
        self.cmd_trigger.setToolTip("Open quick command palette (Ctrl+K)")
        self.cmd_trigger.clicked.connect(self._open_command_palette)
        header.addWidget(self.cmd_trigger, 1)

        header.addStretch(1)

        self.study_status_btn = QPushButton()
        self.study_status_btn.setObjectName("studioUtilityButton")
        self.study_status_btn.setFixedHeight(34)
        self.study_status_btn.setToolTip("Open your study timer")
        self.study_status_btn.clicked.connect(lambda: self._switch_tab(5))
        self.study_status_btn.hide()
        header.addWidget(self.study_status_btn)

        self.recording_pill = role(QFrame(), 'recordingPill')
        self.recording_pill.setFixedHeight(34)
        rec_pill_row = QHBoxLayout(self.recording_pill)
        rec_pill_row.setContentsMargins(10, 0, 5, 0)
        rec_pill_row.setSpacing(7)
        self.recording_dot_lbl = role(QLabel('●'), 'pillDanger')
        self.recording_dot_lbl.setStyleSheet('background: transparent; padding: 0; font-size: 10px;')
        rec_pill_row.addWidget(self.recording_dot_lbl)
        self.signal_widget = EliteAudioWaveform()
        self.signal_widget.setFixedWidth(54)
        rec_pill_row.addWidget(self.signal_widget)
        self.recording_clock = QLabel('00:00:00')
        self.recording_clock.setFont(QFont('Consolas', 9, QFont.Bold))
        rec_pill_row.addWidget(self.recording_clock)
        self.recording_saving_lbl = label('Saving locally', 'muted')
        rec_pill_row.addWidget(self.recording_saving_lbl)
        self.stop_recording_btn = QPushButton('Stop recording')
        self.stop_recording_btn.setObjectName('stopRecordingButton')
        self.stop_recording_btn.setFixedHeight(26)
        self.stop_recording_btn.clicked.connect(self._toggle_recording)
        rec_pill_row.addWidget(self.stop_recording_btn)
        self.recording_pill.hide()
        header.addWidget(self.recording_pill)

        self._rec_clock_timer = QTimer(self)
        self._rec_clock_timer.setInterval(1000)
        self._rec_clock_timer.timeout.connect(self._tick_recording_clock)

        self.top_record_btn = role(QPushButton("● Record lecture"), "primary")
        self.top_record_btn.setFixedHeight(34)
        self.top_record_btn.setToolTip("Set up and start lecture recording")
        self.top_record_btn.clicked.connect(self._open_recording_setup)
        header.addWidget(self.top_record_btn)
        self.phone_btn = QPushButton("Phone")
        self.phone_btn.setObjectName("studioUtilityButton")
        self.phone_btn.setFixedHeight(34)
        self.phone_btn.setToolTip("Receive audio or slides from phone via Wi-Fi QR")
        self.phone_btn.clicked.connect(self._open_phone_inbox)
        header.addWidget(self.phone_btn)
        self.snap_btn = QPushButton("Split")
        self.snap_btn.setObjectName("studioUtilityButton")
        self.snap_btn.setFixedHeight(34)
        self.snap_btn.setToolTip("Snap Lecture Studio to the left half of your screen")
        self.snap_btn.clicked.connect(self._snap_to_left)
        header.addWidget(self.snap_btn)
        self.pin_btn = QPushButton("Pin")
        self.pin_btn.setObjectName("studioUtilityButton")
        self.pin_btn.setMinimumWidth(52)
        self.pin_btn.setFixedHeight(34)
        self.pin_btn.setToolTip("Keep this window on top")
        self.pin_btn.clicked.connect(self._toggle_pin)
        self._update_pin_style()
        header.addWidget(self.pin_btn)
        layout.addWidget(self.header_panel)

        # Auto-hiding status banner (keeps Topbar razor-clean 56px)
        self.status_banner = role(QFrame(), 'statusToast')
        banner_row = QHBoxLayout(self.status_banner)
        banner_row.setContentsMargins(12, 6, 8, 6)
        banner_row.setSpacing(8)
        self.operation_status = AutoStatusLabel(self._sync_status_banner)
        self.operation_status.setWordWrap(True)
        self.operation_status.setMinimumWidth(0)
        role(self.operation_status, "studioStatus")
        banner_row.addWidget(self.operation_status, 1)
        self.capture_status = AutoStatusLabel(self._sync_status_banner)
        role(self.capture_status, "studioStatus")
        self.capture_status.hide()
        banner_row.addWidget(self.capture_status)
        dismiss_status = role(QPushButton('✕'), 'quiet')
        dismiss_status.setFixedSize(22, 22)
        dismiss_status.setToolTip('Dismiss message')
        dismiss_status.clicked.connect(self._dismiss_status_banner)
        banner_row.addWidget(dismiss_status)
        self.status_banner.hide()

        from annie.gui.studio_updates import UpdatePanel
        self.updates_panel = UpdatePanel(self)

        self.recording_panel = role(QFrame(), "recordingBar")
        self.recording_panel.setMinimumHeight(76)
        recording_bar = QHBoxLayout(self.recording_panel)
        recording_bar.setContentsMargins(16, 7, 12, 7)
        recording_bar.setSpacing(10)

        class_field = QWidget()
        class_field.setMinimumWidth(145)
        class_field.setMaximumWidth(520)
        class_column = QVBoxLayout(class_field)
        class_column.setContentsMargins(0, 0, 0, 0)
        class_column.setSpacing(4)
        class_column.addWidget(label("Scheduled class (optional)", "fieldLabel"))
        self.class_picker = ResponsiveComboBox()
        self.class_picker.setMinimumWidth(135)
        self.class_picker.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.class_picker.addItem("Select a class", "")
        self.class_picker.setAccessibleName("Class")
        self.class_picker.currentIndexChanged.connect(self._on_class_picked)
        class_column.addWidget(self.class_picker)
        recording_bar.addWidget(class_field, 5)

        source_field = QWidget()
        source_field.setMinimumWidth(130)
        source_field.setMaximumWidth(250)
        source_column = QVBoxLayout(source_field)
        source_column.setContentsMargins(0, 0, 0, 0)
        source_column.setSpacing(4)
        source_column.addWidget(label("Audio source", "fieldLabel"))
        self.audio_source_picker = ResponsiveComboBox()
        self.audio_source_picker.setMinimumWidth(120)
        self.audio_source_picker.setAccessibleName("Audio source")
        self.audio_source_picker.currentTextChanged.connect(self.audio_source_picker.setToolTip)
        from annie.platform_support import audio_sources
        for title, value in audio_sources():
            self.audio_source_picker.addItem(title, value)
        source_column.addWidget(self.audio_source_picker)
        recording_bar.addWidget(source_field, 3)
        recording_bar.addStretch(1)

        self.audio_check = role(QPushButton('Test audio…'), 'quiet')
        self.audio_check.setToolTip('Check input and set up local models')
        self.audio_check.clicked.connect(self._open_audio_setup)
        recording_bar.addWidget(self.audio_check)
        self.record_btn = QPushButton("Start recording")
        self.record_btn.setObjectName("recordButton")
        self.record_btn.setProperty("state", "idle")
        self.record_btn.setFixedHeight(42)
        self.record_btn.setMinimumWidth(125)
        self.record_btn.clicked.connect(self._toggle_recording)
        recording_bar.addWidget(self.record_btn)

        self.navigation = role(QFrame(), "navigation")
        nav_bar = QBoxLayout(QBoxLayout.TopToBottom, self.navigation)
        nav_bar.setContentsMargins(10, 12, 10, 10)
        self.nav_layout = nav_bar
        nav_bar.setSpacing(6)
        self.workspace_buttons = {}
        self._nav_meta = (
            (HOME_PAGE, 'Home && Today', 'home'),
            (0, 'Lectures', 'mic'),
            (9, 'Plan && Radar', 'calendar'),
            (5, 'Study && GPA', 'study'),
            (SETTINGS_PAGE, 'Settings && Tools', 'settings'),
        )
        for index, title, icon_name in self._nav_meta:
            button = NavItemButton(title)
            role(button, 'nav')
            button.setFixedHeight(36)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            button.setCursor(Qt.PointingHandCursor)
            button.setCheckable(True)
            button.setIconSize(QSize(17, 17))
            button.setToolTip(title)
            button.clicked.connect(lambda checked=False, i=index: self._switch_tab(self._last_lecture_page if i == 0 else i))
            self.workspace_buttons[index] = button
            if index != SETTINGS_PAGE:
                nav_bar.addWidget(button)
                if index == 0:
                    self.review_shortcut_btn = NavItemButton('Review')
                    role(self.review_shortcut_btn, 'nav')
                    self.review_shortcut_btn.setFixedHeight(36)
                    self.review_shortcut_btn.setMinimumWidth(0)
                    self.review_shortcut_btn.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
                    self.review_shortcut_btn.setCursor(Qt.PointingHandCursor)
                    self.review_shortcut_btn.setCheckable(True)
                    self.review_shortcut_btn.setIconSize(QSize(17, 17))
                    self.review_shortcut_btn.setToolTip('Review AI findings with source quotes')
                    self.review_shortcut_btn.clicked.connect(lambda _=False: self._switch_tab(10))
                    nav_bar.addWidget(self.review_shortcut_btn)
        nav_bar.addStretch(1)

        self.sidebar_divider = role(QFrame(), 'sidebarDivider')
        self.sidebar_divider.setFixedHeight(1)
        nav_bar.addWidget(self.sidebar_divider)

        self.prayer_mini_card = role(QFrame(), 'prayerMiniCard')
        self.prayer_mini_card.setCursor(Qt.PointingHandCursor)
        self.prayer_mini_card.installEventFilter(self)
        p_box = QVBoxLayout(self.prayer_mini_card)
        p_box.setContentsMargins(10, 8, 10, 8)
        p_box.setSpacing(4)
        p_top = QHBoxLayout()
        p_top.setSpacing(6)
        self.prayer_mini_title = role(QLabel('● Намаз'), 'prayerMiniTitle')
        self.prayer_mini_title.setMinimumWidth(0)
        self.prayer_mini_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.prayer_mini_countdown = role(QLabel('—:—'), 'prayerMiniTime')
        self.prayer_mini_countdown.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.prayer_mini_countdown.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
        self.prayer_mini_countdown.setMinimumWidth(66)
        p_top.addWidget(self.prayer_mini_title, 1)
        p_top.addWidget(self.prayer_mini_countdown)
        p_box.addLayout(p_top)
        self.prayer_mini_progress = role(QProgressBar(), 'prayerProgress')
        self.prayer_mini_progress.setRange(0, 100)
        self.prayer_mini_progress.setValue(0)
        self.prayer_mini_progress.setTextVisible(False)
        self.prayer_mini_progress.setMinimumWidth(0)
        self.prayer_mini_progress.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.prayer_mini_progress.setFixedHeight(4)
        p_box.addWidget(self.prayer_mini_progress)
        p_bottom = QHBoxLayout()
        p_bottom.setSpacing(6)
        self.prayer_mini_sub = role(QLabel('Открыть расписание'), 'prayerMiniSub')
        self.prayer_mini_sub.setMinimumWidth(0)
        self.prayer_mini_sub.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.prayer_mini_city = role(QLabel(''), 'prayerMiniSub')
        self.prayer_mini_city.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.prayer_mini_city.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
        self.prayer_mini_city.setMinimumWidth(58)
        p_bottom.addWidget(self.prayer_mini_sub, 1)
        p_bottom.addWidget(self.prayer_mini_city)
        p_box.addLayout(p_bottom)
        nav_bar.addWidget(self.prayer_mini_card)

        self.prayer_collapsed_btn = role(QPushButton(''), 'pillAccent')
        self.prayer_collapsed_btn.setFixedSize(40, 38)
        self.prayer_collapsed_btn.setCursor(Qt.PointingHandCursor)
        self.prayer_collapsed_btn.setToolTip('Prayer schedule · Намаз')
        self.prayer_collapsed_btn.clicked.connect(lambda: __import__('annie.prayer_startup', fromlist=['launch']).launch())
        self.prayer_collapsed_btn.hide()
        nav_bar.addWidget(self.prayer_collapsed_btn, 0, Qt.AlignHCenter)

        nav_bar.addWidget(self.workspace_buttons[SETTINGS_PAGE])

        self._prayer_mini_timer = QTimer(self)
        self._prayer_mini_timer.timeout.connect(self._refresh_prayer_mini_card)
        self._prayer_mini_timer.start(1000)
        self._prayer_init_timer = QTimer(self, singleShot=True, interval=0)
        self._prayer_init_timer.timeout.connect(self._refresh_prayer_mini_card)
        self._prayer_init_timer.start()


        # ── 3. Main Workspace Stack ──────────────────────────
        self.stack = StudioStack()

        # Tab 0: Note Fusion Workspace (Granola / Humla Style)
        self.stack.addWidget(self._build_notes_fusion_tab())

        # Tab 1: Live Speech Transcript
        self.transcript_area = QTextEdit()
        self.transcript_area.setObjectName('transcriptBody')
        self.transcript_area.setReadOnly(True)
        self.transcript_area.setPlaceholderText('Open Notes to start a recording, or choose Import audio.')
        self.transcript_area.setContextMenuPolicy(Qt.CustomContextMenu)
        self.transcript_area.customContextMenuRequested.connect(self._transcript_menu)
        self._transcript_viewport = self.transcript_area.viewport()
        self._transcript_viewport.installEventFilter(self)
        transcript_page = QWidget()
        transcript_layout = QVBoxLayout(transcript_page)
        transcript_layout.setContentsMargins(0, 0, 0, 0)
        self.transcript_tools = TranscriptTools()
        self.transcript_tools.changed.connect(self._save_active_lecture)
        self.transcript_tools.changed.connect(self._refresh_speaker_controls)
        self.transcript_tools.analyze_requested.connect(self._request_diarization)
        self.transcript_tools.cancel_requested.connect(self._cancel_diarization)
        self.transcript_tools.export_requested.connect(self._show_export_menu)
        self.transcript_tools.bookmarks.clicked.connect(self._show_transcript_bookmarks)
        self.transcript_tools.bookmark_jump.connect(lambda sec: (self._seek_transcript(sec), self.transcript_tools.play_at(sec)))
        self.transcript_navigation = TranscriptNavigator(self.transcript_area, transcript_page)
        self.transcript_tools.find.clicked.connect(self._open_transcript_search)
        self.transcript_tools.position_changed.connect(self.transcript_navigation.track_playback)
        self.transcript_tools.position_changed.connect(self._highlight_split_playback)
        transcript_layout.addWidget(self.transcript_navigation)
        self.speaker_panel = SpeakerPanel()
        self.speaker_panel.filter_changed.connect(self._filter_transcript)
        self.speaker_panel.sample_requested.connect(self._play_speaker_sample)
        self.speaker_panel.rename_requested.connect(self._rename_speaker)
        self.speaker_panel.merge_requested.connect(self._merge_speaker)
        self.speaker_panel.assign_requested.connect(self._assign_transcript_selection)
        self.speaker_panel.edit_requested.connect(self._edit_current_passage)
        transcript_layout.addWidget(self.speaker_panel)
        self._overlap_windows = []
        self._overlap_rows = set()
        transcript_layout.addWidget(self.transcript_area, 1)
        self.transcript_save_status = label('', 'studioStatus')
        self.transcript_save_status.hide()
        transcript_layout.addWidget(self.transcript_save_status, alignment=Qt.AlignRight)
        self.stack.addWidget(transcript_page)

        # Tab 2: Anki Flashcards + Interactive Flip Card Preview
        self.flashcards_area = QTextEdit()
        self.flashcards_area.setAcceptRichText(False)
        self.flashcards_area.setPlaceholderText(
            'Generate flashcards, or enter one question and answer per line separated by a tab.')
        cards_page = QWidget()
        cards_layout = QVBoxLayout(cards_page)
        cards_layout.setContentsMargins(0, 0, 0, 0)
        cards_layout.setSpacing(8)
        card_actions = QHBoxLayout()
        card_actions.addWidget(label('Flashcards', 'title'), 1)
        for title, callback in (('Add card…', self._add_flashcard), ('Export TSV…', self._export_flashcards),
                                ('Study in Studio →', self._open_lecture_in_flashcards_studio)):
            card_button = role(QPushButton(title), 'pillAccent' if title.startswith('Study') else '')
            card_button.clicked.connect(callback)
            card_actions.addWidget(card_button)
        cards_layout.addLayout(card_actions)

        self.flashcard_preview_box = role(QFrame(), 'insetCard')
        fp_col = QVBoxLayout(self.flashcard_preview_box)
        fp_col.setContentsMargins(14, 12, 14, 12)
        fp_col.setSpacing(10)
        fp_top = QHBoxLayout()
        self._fc_idx = 0
        self._fc_flipped = False
        self._fc_rows = []
        self.flashcard_side_pill = role(QLabel('Question'), 'pillAccent')
        fp_top.addWidget(self.flashcard_side_pill)
        self.flashcard_counter = label('CARD 0 OF 0 · CLICK TO FLIP', 'muted')
        fp_top.addWidget(self.flashcard_counter, 1)
        fp_prev = role(QPushButton('‹ Prev'), 'quiet')
        fp_prev.clicked.connect(lambda: self._step_flashcard(-1))
        fp_next = role(QPushButton('Next ›'), 'quiet')
        fp_next.clicked.connect(lambda: self._step_flashcard(1))
        fp_top.addWidget(fp_prev)
        fp_top.addWidget(fp_next)
        fp_col.addLayout(fp_top)
        self.flashcard_flip_btn = role(QPushButton('Click to flip'), 'flipCard')
        self.flashcard_flip_btn.setMinimumHeight(148)
        self.flashcard_flip_btn.setCursor(Qt.PointingHandCursor)
        self.flashcard_flip_btn.clicked.connect(self._flip_flashcard_preview)
        fp_col.addWidget(self.flashcard_flip_btn)
        fp_grade = QHBoxLayout()
        fp_grade.setSpacing(8)
        fp_grade.addStretch(1)
        for g_lbl, g_role, g_rating in (('Again', 'pillDanger', 1), ('Hard', 'pillWarn', 2), ('Good', 'primary', 3), ('Easy', 'pillAccent', 4)):
            gb = role(QPushButton(g_lbl), g_role)
            gb.setCursor(Qt.PointingHandCursor)
            gb.clicked.connect(lambda _=False, r=g_rating: self._rate_inline_flashcard(r))
            fp_grade.addWidget(gb)
        fp_grade.addStretch(1)
        fp_col.addLayout(fp_grade)
        self.flashcard_preview_box.hide()
        cards_layout.addWidget(self.flashcard_preview_box)

        deck_bar = QHBoxLayout()
        deck_bar.addWidget(label('Deck editor (Question ⇥ Answer)', 'muted'), 1)
        self._fc_raw_toggle = role(QPushButton('Show raw TSV ▾'), 'quiet')
        self._fc_raw_toggle.setCheckable(True)
        self._fc_raw_toggle.setChecked(True)
        self._fc_raw_toggle.toggled.connect(lambda c: (
            self.flashcards_area.setVisible(c),
            self._fc_raw_toggle.setText('Hide raw TSV ▴' if c else 'Show raw TSV ▾'),
        ))
        deck_bar.addWidget(self._fc_raw_toggle)
        cards_layout.addLayout(deck_bar)
        cards_layout.addWidget(self.flashcards_area, 1)
        self.flashcards_area.textChanged.connect(self._refresh_flashcard_preview)
        self.stack.addWidget(cards_page)

        # Tab 3: Study Chat
        self.stack.addWidget(self._build_chat_tab())

        # Tab 4: Weekly Timetable
        self.timetable_view = EliteTimetableView()
        self.timetable_view.select_class.connect(self._on_timetable_class_selected)
        self.stack.addScrollableWidget(self.timetable_view)

        from annie.gui.gpa_tracker import GpaTrackerPage
        self.gpa_page = GpaTrackerPage(self)

        from annie.gui.study_timer import StudyTimerPage
        self.study_page = StudyTimerPage(self, gpa_store=self.gpa_page.store)
        self.study_page.open_gpa_requested.connect(lambda: self._switch_tab(6))
        self.gpa_page.changed.connect(self.study_page.refresh_gpa)
        self.stack.addScrollableWidget(self.study_page)
        self.timetable_view.set_study_store(self.study_page.store)
        self.study_page.sessions_changed.connect(self.timetable_view.reload_local_sessions)
        self.study_page.timer_changed.connect(self._update_study_status)
        self.study_page._tick()

        self.stack.addScrollableWidget(self.gpa_page)

        from annie.gui.habit_tracker import HabitTrackerPage
        self.habits_page = HabitTrackerPage(self)
        self.stack.addScrollableWidget(self.habits_page)

        from annie.gui.weekly_planner import WeeklyPlannerPage
        self.planner_page = WeeklyPlannerPage(self)
        self.stack.addScrollableWidget(self.planner_page)

        from annie.gui.today import TodayPage
        self.today_page = TodayPage(self)
        self.today_page.navigate.connect(self._switch_tab)
        self.due_cards = QPushButton('Review flashcards')
        self.due_cards.clicked.connect(self._review_flashcards)
        self.today_page.set_due_cards_button(self.due_cards)
        self.today_page.study_requested.connect(self._start_daily_study)
        self.stack.addWidget(self.today_page)
        self.timetable_view.events_loaded.connect(self.today_page.set_events)
        from annie.gui.lecture_review import LectureReviewPage
        self.review_page = LectureReviewPage(self)
        self.review_page.actions_changed.connect(self.today_page.reload)
        self.review_page.evidence_requested.connect(self._show_transcript_evidence)
        self.stack.addScrollableWidget(self.review_page)
        from annie.gui.lecture_lab import LectureLabPage
        self.lab_page = LectureLabPage(self)
        self.lab_page.evidence_requested.connect(self._show_lab_evidence)
        self.stack.addWidget(self.lab_page)
        self.today_page.lab_requested.connect(self._open_study_lab)
        from annie.gui.campus_radar import RadarPage
        self.radar_page = RadarPage(self)
        self.radar_page.changes_updated.connect(self.today_page.reload)
        self.stack.addScrollableWidget(self.radar_page)

        self.home_page = StudioHome(
            self._open_recording_setup,
            self._import_audio,
            self._open_library,
            lambda: self._switch_tab(9),
            lambda: self._switch_tab(5),
            phone_qr=self._open_phone_inbox,
            review=lambda: self._switch_tab(10),
            open_lecture=self._open_lecture_path,
            flashcards=lambda: self._switch_tab(FLASHCARDS_PAGE),
            insights=lambda: self._switch_tab(STUDENT_HUB_PAGE),
        )
        self.home_page.refresh_summary(DATA_DIR)
        self.stack.addScrollableWidget(self.home_page)
        self.lecture_tools = self._build_lecture_tools()
        self.stack.addScrollableWidget(self.lecture_tools)
        self.settings_page = self._build_settings_page()
        self.stack.addScrollableWidget(self.settings_page)

        from annie.gui.flashcards_studio import FlashcardsStudioPage
        from annie.gui.student_hub import StudentHubPage
        self.flashcards_page = FlashcardsStudioPage(DATA_DIR, self)
        self.flashcards_page.open_lecture_requested.connect(lambda p: self._open_lecture_path(Path(p)))
        self.stack.addScrollableWidget(self.flashcards_page)

        self.student_hub_page = StudentHubPage(DATA_DIR, self)
        self.stack.addScrollableWidget(self.student_hub_page)

        self.flashcards_page.cards_changed.connect(self._on_flashcards_or_hub_changed)
        self.student_hub_page.cards_changed.connect(self._on_flashcards_or_hub_changed)
        self.student_hub_page.cram_course_requested.connect(self._open_course_cram)
        self.student_hub_page.focus_course_requested.connect(self._start_course_focus)
        self.student_hub_page.drill_weak_cards_requested.connect(self._drill_weak_flashcards)
        self.gpa_page.changed.connect(self.student_hub_page.reload)
        self.study_page.sessions_changed.connect(self.student_hub_page.reload)

        self.workspace_body = QBoxLayout(QBoxLayout.LeftToRight)
        self.workspace_body.setContentsMargins(0, 0, 0, 0)
        self.workspace_body.setSpacing(0)
        self.workspace_body.addWidget(self.navigation)
        self.content_container = QWidget()
        self.content_container.setObjectName('homeContent')
        content = self.content_layout = QVBoxLayout(self.content_container)
        content.setContentsMargins(20, 16, 20, 14)
        content.setSpacing(10)
        self.lecture_navigation, lecture_bar, self.lecture_buttons = self._section_navigation(
            ((0, 'Notes + Transcript'), (1, 'Full Transcript'), (2, 'Flashcards'), (10, 'Review actions'), (LECTURE_TOOLS_PAGE, 'Tools')))
        self.library_button = role(QPushButton('Library…'), 'quiet')
        self.library_button.setToolTip('Open saved lectures')
        self.library_button.clicked.connect(self._open_library)
        lecture_bar.addWidget(self.library_button)
        self.import_audio_button = role(QPushButton('Import audio…'), 'quiet')
        self.import_audio_button.clicked.connect(self._import_audio)
        lecture_bar.addWidget(self.import_audio_button)
        self.plan_navigation, plan_bar, self.plan_buttons = self._section_navigation(
            ((9, 'Today'), (4, 'Schedule'), (8, 'Weekly plan'), (12, 'Campus Radar')))
        deadlines = role(QPushButton('Deadlines…'), 'quiet')
        deadlines.clicked.connect(self._open_deadline_inbox)
        plan_bar.addWidget(deadlines)
        calendar_export = role(QPushButton('Export calendar…'), 'quiet')
        calendar_export.clicked.connect(self._export_calendar)
        plan_bar.addWidget(calendar_export)
        self.study_navigation, study_bar, self.study_buttons = self._section_navigation(
            ((5, 'Timer && GPA'), (FLASHCARDS_PAGE, 'Flashcards'),
             (STUDENT_HUB_PAGE, 'Exams && Insights'), (6, 'Courses'),
             (7, 'Routines'), (11, 'Labs')))
        self.sections = {0: (self.lecture_navigation, self.lecture_buttons),
                         9: (self.plan_navigation, self.plan_buttons),
                         5: (self.study_navigation, self.study_buttons)}
        content.addWidget(self.updates_panel)
        self.lecture_context_bar = role(QFrame(), 'insetCard')
        ctx_row = QHBoxLayout(self.lecture_context_bar)
        ctx_row.setContentsMargins(12, 7, 12, 7)
        ctx_row.setSpacing(8)
        self.ctx_course_badge = role(QLabel('Lecture'), 'courseBadge')
        ctx_row.addWidget(self.ctx_course_badge)
        self.ctx_title_lbl = label('Untitled lecture', 'section')
        self.ctx_title_lbl.setMinimumWidth(0)
        self.ctx_title_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        ctx_row.addWidget(self.ctx_title_lbl, 1)
        self.ctx_meta_lbl = label('Local-first · Auto-saved', 'muted')
        ctx_row.addWidget(self.ctx_meta_lbl)
        self.ctx_ink_btn = role(QPushButton('Slides && Ink'), 'quiet')
        self.ctx_ink_btn.setToolTip('Annotate lecture slides synced to audio time')
        self.ctx_ink_btn.clicked.connect(self._open_annotations)
        ctx_row.addWidget(self.ctx_ink_btn)
        self.lecture_context_bar.hide()
        content.addWidget(self.lecture_context_bar)

        content.addWidget(self.lecture_navigation)
        content.addWidget(self.plan_navigation)
        content.addWidget(self.study_navigation)
        content.addWidget(self.status_banner)
        content.addWidget(self.recording_panel)
        content.addWidget(self.transcript_tools)
        content.addWidget(self.stack, 1)
        self.workspace_body.addWidget(self.content_container, 1)
        layout.addLayout(self.workspace_body, 1)

        # ── 4. Bottom Clean Action Bar ───────────────────────
        self.bottom_panel = role(QFrame(), "studioFooter")
        bottom_bar = QHBoxLayout(self.bottom_panel)
        bottom_bar.setContentsMargins(10, 8, 8, 2)
        bottom_bar.setSpacing(8)

        # Quick context input
        self.subject_input = QLineEdit()
        self.subject_input.setPlaceholderText("Course or topic…")
        self.subject_input.setAccessibleName('Lecture course or topic')
        self.subject_input.setObjectName("courseContextInput")
        bottom_bar.addWidget(self.subject_input, 1)
        self.lecture_save_status = label('', 'studioStatus')
        bottom_bar.addWidget(self.lecture_save_status)

        # Gen Anki Cards Button
        self.gen_anki_btn = QPushButton("Make flashcards")
        role(self.gen_anki_btn, "warmAction")
        self.gen_anki_btn.setFixedHeight(38)
        self.gen_anki_btn.setMinimumWidth(135)
        self.gen_anki_btn.clicked.connect(self._generate_anki)
        bottom_bar.addWidget(self.gen_anki_btn)

        # Export Menu Button (Copy, Obsidian .md, HTML/PDF, .txt)
        self.export_btn = QPushButton("Export…")
        self.export_btn.setObjectName("exportButton")
        self.export_btn.setFixedHeight(38)
        self.export_btn.setMinimumWidth(110)
        self.export_btn.clicked.connect(self._show_export_menu)
        self.export_feedback_timer = QTimer(self, singleShot=True, interval=2000)
        self.export_feedback_timer.timeout.connect(self._restore_export_label)
        bottom_bar.addWidget(self.export_btn)

        content.addWidget(self.bottom_panel)

        self.worker = None
        for editor in (self.user_scratchpad, self.notes_area, self.flashcards_area):
            editor.textChanged.connect(self._lecture_edited)
        self.subject_input.textEdited.connect(self._lecture_edited)
        self.transcript_tools.display(self._lecture)
        self._load_classes()
        role(self.operation_status, "studioStatus")
        role(self.fuse_btn, "primary")
        apply_theme(self)
        self._refresh_chrome_icons()
        self._refresh_nav_badges()
        self._refresh_lecture_context_bar()
        self._shortcuts = []
        for index in range(9):
            self._shortcuts.append(QShortcut(f"Ctrl+{index + 1}", self,
                activated=lambda i=index: self._switch_tab(i)))
        self._shortcuts.append(QShortcut("Ctrl+Return", self, activated=self.fuse_btn.click))
        self._shortcuts.append(QShortcut("Ctrl+K", self, activated=self._open_command_palette))
        self._shortcuts.append(QShortcut(QKeySequence(QKeySequence.Open), self, activated=self._open_library))
        self._shortcuts.append(QShortcut("F2", self.transcript_area,
            context=Qt.WidgetWithChildrenShortcut, activated=self._edit_current_passage))
        for key, callback in ((QKeySequence(QKeySequence.Find), self._open_transcript_search),
                              ('F3', self.transcript_navigation.move_match),
                              ('Shift+F3', lambda: self.transcript_navigation.move_match(-1))):
            self._shortcuts.append(QShortcut(key, transcript_page,
                context=Qt.WindowShortcut, activated=callback))
        self._switch_tab(HOME_PAGE)

    def _create_tab_btn(self, text: str, style='nav') -> QPushButton:
        btn = role(QPushButton(text), style)
        btn.setFixedHeight(36)
        btn.setMinimumWidth(0)
        btn.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setCheckable(True)
        return btn

    def _section_navigation(self, pages):
        panel = role(QFrame(), 'lectureNavigation')
        bar = QHBoxLayout(panel)
        bar.setContentsMargins(3, 3, 3, 3)
        bar.setSpacing(3)
        buttons = {}
        for page, title in pages:
            tab = self._create_tab_btn(title, style='lectureNav')
            tab.clicked.connect(lambda checked=False, index=page: self._switch_tab(index))
            buttons[page] = tab
            bar.addWidget(tab)
        bar.addStretch(1)
        return panel, bar, buttons

    def _build_lecture_tools(self):
        return StudioCommands('Lecture tools', 'Work with the open lecture or bring in another file.', (
            ('Add material', (
                ('Import audio…', self._import_audio),
                ('Import a slide or photo…', self._import_slide),
                ('Receive files from phone…', self._open_phone_inbox),
                ('Open a transcript file…', self._open_saved_transcript),
            )),
            ('Manage this lecture', (
                ('Edit title, course or date…', self._edit_lecture_details),
                ('Open revision history…', self._restore_lecture_revision),
            )),
            ('Study from this lecture', (
                ('Create an exam prep guide…', self._create_exam_prep_guide),
                ('Practice from sources…', self._open_course_practice),
                ('Draw on lecture slides…', self._open_annotations),
                ('Open the lecture assistant', lambda: self._switch_tab(3)),
            )),
        ))

    def _build_settings_page(self):
        from annie import config as cfg
        from annie.prayer_startup import launch as launch_prayer_widget
        from annie.utils.nu_links import open_moodle, open_registrar, open_my_nu
        top_box = QWidget()
        top_col = QVBoxLayout(top_box)
        top_col.setContentsMargins(0, 0, 0, 0)
        top_col.setSpacing(12)
        self.theme_picker = ThemePickerCard(current_theme_name())
        self.theme_picker.theme_selected.connect(self._apply_studio_theme)
        top_col.addWidget(self.theme_picker)
        self.dock_settings_card = FloatingDockSettingsCard(cfg.DOCK_STYLE, cfg.DOCK_ICON_STYLE)
        self.dock_settings_card.dock_style_changed.connect(self._set_dock_style)
        self.dock_settings_card.icon_style_changed.connect(self._set_dock_icon_style)
        self.dock_settings_card.preview_dock_requested.connect(self._preview_floating_dock)
        top_col.addWidget(self.dock_settings_card)
        self.notifications_card = NotificationsAndIntroCard(
            prayer_enabled=cfg.PRAYER_REMINDERS_ENABLED,
            lead_minutes=cfg.PRAYER_REMINDER_MINUTES,
            splash_enabled=cfg.STARTUP_SPLASH_ENABLED,
        )
        self.notifications_card.settings_updated.connect(self._save_notification_preferences)
        self.notifications_card.preview_splash.connect(self._preview_bismillah_splash)
        self.notifications_card.preview_prayer.connect(self._preview_prayer_reminder)
        self.notifications_card.preview_event.connect(self._preview_event_reminder)
        top_col.addWidget(self.notifications_card)
        self.settings_overview = SettingsOverviewGrid(
            DATA_DIR, launch_prayer_widget, self._open_app_activity, self._open_personal_budget
        )
        top_col.addWidget(self.settings_overview)
        top_box.theme_buttons = self.theme_picker.theme_buttons
        top_box.dock_style_buttons = self.dock_settings_card.dock_style_buttons
        top_box.dock_icon_buttons = self.dock_settings_card.dock_icon_buttons
        return StudioCommands('Settings', 'Set up audio, choose a theme, configure reminders, or find saved files.', (
            ('Recording and accounts', (
                ('Test audio and manage models…', self._open_audio_setup),
                ('Accounts and setup…', self._open_studio_setup),
            )),
            ('University connections', (
                ('Import Moodle calendar…', self._open_moodle_setup),
                ('Open Moodle', open_moodle),
                ('Open Registrar', open_registrar),
                ('Open My.NU', open_my_nu),
            )),
            ('Local files', (
                ('Open saved recordings', lambda: self._open_profile_folder('recordings')),
                ('Open saved study materials', lambda: self._open_profile_folder('library')),
            )),
            ('Application', (
                ('Check for updates', self.updates_panel.check_button),
                ('Open prayer times widget', launch_prayer_widget),
            )),
            ('Personal tools', (
                ('Application activity…', self._open_app_activity),
                ('Personal budget…', self._open_personal_budget),
            )),
        ), top_widget=top_box)

    def _save_notification_preferences(self, prayer_enabled, lead_minutes, splash_enabled):
        from annie import config as cfg
        cfg.PRAYER_REMINDERS_ENABLED = bool(prayer_enabled)
        cfg.PRAYER_REMINDER_MINUTES = max(1, min(60, int(lead_minutes)))
        cfg.STARTUP_SPLASH_ENABLED = bool(splash_enabled)
        try:
            cfg.save_settings()
        except Exception:
            pass
        self.settings_changed.emit()

    def _preview_bismillah_splash(self):
        from annie.gui.startup_splash import BismillahSplash
        if self._preview_splash is not None:
            self._preview_splash.dismiss_now()
        self._preview_splash = BismillahSplash()
        self._preview_splash.play(duration_ms=2200)

    def _preview_prayer_reminder(self):
        from annie.prayer_reminders import PrayerReminder, PrayerReminderPopup
        if self._preview_prayer_popup is None:
            self._preview_prayer_popup = PrayerReminderPopup()
            self._preview_prayer_popup.open_prayer_requested.connect(
                lambda: __import__('annie.prayer_startup', fromlist=['launch']).launch()
            )
        when = datetime.datetime.now().astimezone() + datetime.timedelta(minutes=10)
        sample = PrayerReminder(
            key='preview:Asr',
            prayer_name='Asr',
            russian_name='Аср',
            prayer_time=when,
            minutes_left=10,
            title=f'До Асра осталось 10 мин · {when:%H:%M}',
            subtitle='Сделай омовение — скоро время Асра, не пропусти намаз',
        )
        self._preview_prayer_popup.present(sample)

    def _preview_event_reminder(self):
        from annie import config as cfg
        from annie.meeting_prompt import MeetingPrompt
        if self._preview_event_prompt is None:
            self._preview_event_prompt = MeetingPrompt()
            self._preview_event_prompt.dismissed.connect(self._preview_event_prompt.dismiss_animated)
        self._preview_event_prompt.present(
            'Starts in 10 minutes',
            'CSCI 231 · Algorithms',
            cfg.MEETING_PROMPT_AUDIO_SOURCE,
            show_action=False,
        )

    def _apply_studio_theme(self, theme_key):
        set_studio_theme(theme_key, persist=True)
        if hasattr(self, 'theme_picker'):
            self.theme_picker.set_active_theme(theme_key)
        apply_theme(self, theme_key)
        self._update_pin_style()
        self._refresh_chrome_icons()
        if self._mini_dock is not None:
            self._mini_dock.apply_dock_theme()
        if hasattr(self, 'dock_settings_card'):
            self.dock_settings_card.refresh_icons()
        if self._preview_prayer_popup is not None and self._preview_prayer_popup.isVisible():
            self._preview_prayer_popup.apply_theme()
        if self._preview_event_prompt is not None and self._preview_event_prompt.isVisible():
            self._preview_event_prompt._apply_prompt_theme()
        if hasattr(self, 'shell_surface'):
            self.shell_surface.update()
        if hasattr(self, 'signal_widget'):
            self.signal_widget.update()
        if hasattr(self, 'study_page') and hasattr(self.study_page, 'focus_ring'):
            self.study_page.focus_ring.update()
        if hasattr(self, 'timetable_view'):
            self.timetable_view.refresh_overlays()
            if hasattr(self.timetable_view, 'grid'):
                self.timetable_view.grid.viewport().update()
        if hasattr(self, 'transcript_navigation'):
            self.transcript_navigation._paint_selections()
        if hasattr(self, 'lab_page') and hasattr(self.lab_page, 'canvas'):
            self.lab_page.canvas.update()
        if hasattr(self, 'gpa_page'):
            self.gpa_page.reload()
        if hasattr(self, 'habits_page'):
            self.habits_page.reload()
        if hasattr(self, 'flashcards_page'):
            self.flashcards_page.reload()
        if hasattr(self, 'student_hub_page'):
            self.student_hub_page.reload()
        if self._transcript_segments:
            self._render_transcript(refresh_speakers=False)

    def _refresh_chrome_icons(self):
        pal = current_palette()
        muted_col = pal['muted']
        accent_col = pal['accent']
        if hasattr(self, 'rail_toggle_btn'):
            self.rail_toggle_btn.setText('')
            self.rail_toggle_btn.setIcon(vector_icon('sidebar', muted_col, 17))
        if hasattr(self, 'phone_btn'):
            self.phone_btn.setIcon(vector_icon('phone', muted_col, 15))
        if hasattr(self, 'pin_btn'):
            self.pin_btn.setIcon(vector_icon('pin', accent_col if self._is_pinned else muted_col, 15))
        if hasattr(self, 'ctx_ink_btn'):
            self.ctx_ink_btn.setIcon(vector_icon('ink', muted_col, 14))
        cur = self.stack.currentIndex() if hasattr(self, 'stack') else HOME_PAGE
        for index, _title, icon_name in getattr(self, '_nav_meta', ()):
            btn = self.workspace_buttons.get(index)
            if btn is not None:
                col = accent_col if btn.isChecked() else muted_col
                btn.setIcon(vector_icon(icon_name, col, 17))
        if hasattr(self, 'review_shortcut_btn'):
            self.review_shortcut_btn.setIcon(vector_icon('review', accent_col if cur == 10 else muted_col, 17))
        if hasattr(self, 'prayer_collapsed_btn'):
            self.prayer_collapsed_btn.setIcon(vector_icon('crescent', pal['prayer'], 17))

    def _refresh_nav_badges(self):
        try:
            from annie.lecture_archive import library_entries
            lec_count = sum(1 for _ in library_entries(DATA_DIR))
            btn = self.workspace_buttons.get(0)
            if btn is not None and hasattr(btn, 'set_badge'):
                btn.set_badge(str(lec_count) if lec_count else '')
        except Exception:
            pass
        try:
            from annie.lecture_actions import ActionStore
            from annie.obligations import ObligationStore
            pending = len(ObligationStore(DATA_DIR).list_proposals('pending')) + len(ActionStore(DATA_DIR).list_actions('pending'))
            if hasattr(self, 'review_shortcut_btn'):
                self.review_shortcut_btn.set_badge(str(pending) if pending else '')
        except Exception:
            pass

    def _refresh_lecture_context_bar(self):
        if not hasattr(self, 'lecture_context_bar'):
            return
        idx = self.stack.currentIndex() if hasattr(self, 'stack') else HOME_PAGE
        tools_visible = hasattr(self, 'transcript_tools') and (idx == 1 or (idx == 0 and self.width() >= 760))
        self.lecture_context_bar.setVisible((idx in LECTURE_PAGES) and (not tools_visible) and self.width() >= 760)
        course = self.subject_input.text().strip() or 'Lecture'
        title = self._lecture.get('title') or self._lecture.get('source_name') or 'Untitled lecture'
        segs = len(self._transcript_segments)
        revs = len(self._lecture.get('revisions') or ())
        date_str = self._lecture.get('lecture_date') or 'Local-first'
        meta = f'{date_str} · {segs} segment(s)' + (f' · Rev v{revs + 1}' if revs else '')
        self.ctx_course_badge.setText(course[:24])
        self.ctx_title_lbl.setText(title)
        self.ctx_meta_lbl.setText(meta)

    def _refresh_flashcard_preview(self):
        if not hasattr(self, 'flashcard_preview_box'):
            return
        from annie.flashcard_review import parse_cards
        self._fc_rows = parse_cards(self.flashcards_area.toPlainText())
        if not self._fc_rows or self.height() < 560:
            self.flashcard_preview_box.hide()
            return
        self._fc_idx = max(0, min(self._fc_idx, len(self._fc_rows) - 1))
        self._render_flashcard_preview()
        self.flashcard_preview_box.show()

    def _render_flashcard_preview(self):
        if not self._fc_rows:
            return
        from annie.flashcard_review import is_cloze_text, render_cloze_back, render_cloze_front
        card = self._fc_rows[self._fc_idx]
        if isinstance(card, (tuple, list)):
            q_txt = card[0] if len(card) > 0 else ''
            a_txt = card[1] if len(card) > 1 else ''
        else:
            q_txt = card.get('front') or card.get('question') or ''
            a_txt = card.get('back') or card.get('answer') or ''
        side = 'Answer' if self._fc_flipped else ('Cloze' if is_cloze_text(q_txt) else 'Question')
        if hasattr(self, 'flashcard_side_pill'):
            self.flashcard_side_pill.setText(side)
            role(self.flashcard_side_pill, 'pillSuccess' if self._fc_flipped else 'pillAccent')
            self.flashcard_side_pill.style().unpolish(self.flashcard_side_pill)
            self.flashcard_side_pill.style().polish(self.flashcard_side_pill)
        self.flashcard_counter.setText(f'Card {self._fc_idx + 1} of {len(self._fc_rows)} · Click card to flip')
        if is_cloze_text(q_txt):
            shown = render_cloze_back(q_txt) if self._fc_flipped else render_cloze_front(q_txt)
        else:
            shown = a_txt if self._fc_flipped else q_txt
        self.flashcard_flip_btn.setText(shown.replace('&', '&&'))

    def _rate_inline_flashcard(self, rating):
        if not self._fc_rows:
            return
        import hashlib
        from annie.flashcard_review import CardReviews
        card = self._fc_rows[self._fc_idx]
        q_txt = card[0] if isinstance(card, (tuple, list)) else (card.get('front') or '')
        a_txt = card[1] if isinstance(card, (tuple, list)) else (card.get('back') or '')
        doc_id = self._lecture.get('id', '')
        identity = hashlib.sha256(f"{doc_id}\0{q_txt}\0{a_txt}".encode()).hexdigest()
        try:
            due = CardReviews(DATA_DIR).rate(identity, rating)
            self.operation_status.setText(f'Card saved · next review {due.astimezone():%d %b, %H:%M}.')
        except (ImportError, OSError, ValueError) as exc:
            self.operation_status.setText(f'Could not save review: {exc}')
            return
        self._refresh_due_cards()
        if hasattr(self, 'flashcards_page'):
            self.flashcards_page.reload()
        self._step_flashcard(1)

    def _open_lecture_in_flashcards_studio(self):
        if self._save_active_lecture():
            doc_id = self._lecture.get('id')
            self._switch_tab(FLASHCARDS_PAGE)
            if hasattr(self, 'flashcards_page') and doc_id:
                self.flashcards_page.reload(select_deck_id=f'lecture:{doc_id}')

    def _flip_flashcard_preview(self):
        if self._fc_rows:
            self._fc_flipped = not self._fc_flipped
            self._render_flashcard_preview()
            pulse_flip(self.flashcard_flip_btn)

    def _step_flashcard(self, step):
        if self._fc_rows:
            self._fc_idx = (self._fc_idx + step) % len(self._fc_rows)
            self._fc_flipped = False
            self._render_flashcard_preview()
            pulse_flip(self.flashcard_flip_btn)

    def _sync_status_banner(self):
        if not hasattr(self, 'status_banner'):
            return
        op = self.operation_status.text().strip() if hasattr(self, 'operation_status') else ''
        cap = self.capture_status.text().strip() if hasattr(self, 'capture_status') else ''
        show = bool(op or cap)
        was_visible = self.status_banner.isVisible()
        self.status_banner.setVisible(show)
        if show and not was_visible:
            fade_in_widget(self.status_banner, duration=150, start_opacity=0.2)

    def _dismiss_status_banner(self):
        self.operation_status.setText('')
        self.capture_status.setText('')
        self.status_banner.hide()

    def _tick_recording_clock(self):
        if not self._recording or self._capture_clock is None:
            return
        elapsed = max(0, int(monotonic() - self._capture_clock))
        hrs, rem = divmod(elapsed, 3600)
        mins, sec = divmod(rem, 60)
        self.recording_clock.setText(f'{hrs:02}:{mins:02}:{sec:02}')

    def _toggle_sidebar_rail(self):
        prev_w = self.navigation.width()
        self._rail_collapsed = not self._rail_collapsed
        self._apply_responsive_layout()
        if self.width() >= 900 and self.isVisible() and prev_w > 0:
            target_w = 66 if self._rail_collapsed else 228
            if prev_w != target_w:
                self.navigation.setMinimumWidth(prev_w)
                self.navigation.setMaximumWidth(prev_w)
                animate_width(self.navigation, target_w, duration=210)

    def _refresh_prayer_mini_card(self):
        if not hasattr(self, 'prayer_mini_title'):
            return
        try:
            from annie.prayer_times import PRAYERS, PrayerStore, next_prayer, today_schedule
            store = PrayerStore(DATA_DIR)
            settings = store.settings()
            data = store.cache(settings)
            now = datetime.datetime.now(datetime.timezone.utc)
            upcoming = next_prayer(data, now) if data else None
            current = today_schedule(data, now) if data else None
            if upcoming:
                when, name = upcoming
                secs = max(0, int(when.timestamp() - now.timestamp()))
                hrs, rem = divmod(secs, 3600)
                mins, sec = divmod(rem, 60)
                genitive = {'Fajr': 'Фаджра', 'Dhuhr': 'Зухра', 'Asr': 'Асра', 'Maghrib': 'Магриба', 'Isha': 'Иша'}
                names_ru = {'Fajr': 'Фаджр', 'Dhuhr': 'Зухр', 'Asr': 'Аср', 'Maghrib': 'Магриб', 'Isha': 'Иша'}
                self.prayer_mini_title.setText(f'● До {genitive[name]}')
                self.prayer_mini_countdown.setText(f'{hrs:02}:{mins:02}:{sec:02}')
                city = settings.city.split(',', 1)[0].strip() or 'Almaty'
                self.prayer_mini_sub.setText(f'{names_ru[name]} {when.strftime("%H:%M")}')
                self.prayer_mini_city.setText(city)
                if hasattr(self, 'prayer_collapsed_btn'):
                    self.prayer_collapsed_btn.setToolTip(f'До {genitive[name]} {hrs:02}:{mins:02}:{sec:02} · {city}')

                # Progress fraction between preceding prayer timestamp and next prayer timestamp
                all_ts = sorted(
                    datetime.datetime.fromisoformat(day['times'][p]).timestamp()
                    for day in data.get('days', [])
                    for p in PRAYERS
                    if p in day.get('times', {})
                )
                prev_ts = max((ts for ts in all_ts if ts <= now.timestamp()), default=None)
                next_ts = when.timestamp()
                pct = 0
                if prev_ts is not None and next_ts > prev_ts:
                    pct = max(4, min(100, int(100 * (now.timestamp() - prev_ts) / (next_ts - prev_ts))))
                self.prayer_mini_progress.setValue(pct)
            elif current:
                self.prayer_mini_title.setText('● Намаз')
                self.prayer_mini_countdown.setText('Сегодня')
                self.prayer_mini_sub.setText(settings.city or 'Расписание')
                self.prayer_mini_city.setText('')
                self.prayer_mini_progress.setValue(0)
            else:
                self.prayer_mini_title.setText('● Намаз')
                self.prayer_mini_countdown.setText('—:—')
                self.prayer_mini_sub.setText('Открыть виджет')
                self.prayer_mini_city.setText('')
                self.prayer_mini_progress.setValue(0)
        except Exception:
            self.prayer_mini_title.setText('● Намаз')
            self.prayer_mini_countdown.setText('—:—')
            self.prayer_mini_sub.setText('Открыть расписание')
            self.prayer_mini_city.setText('')
            if hasattr(self, 'prayer_mini_progress'):
                self.prayer_mini_progress.setValue(0)
        if hasattr(self, 'prayer_mini_card'):
            self.prayer_mini_card.updateGeometry()

    def _open_command_palette(self):
        from annie.prayer_startup import launch as launch_prayer_widget
        actions = [
            ('Start / Stop lecture recording', 'Global header', self._toggle_recording),
            ('Go to Home & Today', 'Workspace', lambda: self._switch_tab(HOME_PAGE)),
            ('Open Lectures · Notes & Transcript', 'Workspace', lambda: self._switch_tab(self._last_lecture_page)),
            ('Draw on Lecture Slides & Ink', 'Lectures', self._open_annotations),
            ('Review pending AI lecture findings', 'AI Review', lambda: self._switch_tab(10)),
            ('Open Weekly Schedule & Campus Radar', 'Plan', lambda: self._switch_tab(4)),
            ('Open Focus Timer & GPA Simulator', 'Study', lambda: self._switch_tab(5)),
            ('Open Flashcards Studio (Make & Solve)', 'Active Recall', lambda: self._switch_tab(FLASHCARDS_PAGE)),
            ('Start Due Flashcards FSRS Review', 'Spaced Repetition', self._review_flashcards),
            ('Open Exams, Heatmap & Mistake Notebook', 'Insights', lambda: self._switch_tab(STUDENT_HUB_PAGE)),
            ('Log a Mistake to Notebook', 'Mistake Log', self._open_add_mistake),
            ('Open Courses & GPA What-If', 'Grades', lambda: self._switch_tab(6)),
            ('Open lecture library', 'Ctrl+O', self._open_library),
            ('Receive files from phone (Wi-Fi QR)', 'Upload', self._open_phone_inbox),
            ('Open Prayer widget · Намаз', 'Desktop', launch_prayer_widget),
            ('Settings & Appearance', 'Preferences', lambda: self._switch_tab(SETTINGS_PAGE)),
            ('Preview Floating Mini Dock', 'Dock', self._preview_floating_dock),
        ]
        try:
            from itertools import islice
            from annie.lecture_archive import library_entries
            for path, doc in islice(library_entries(DATA_DIR), 6):
                title = doc.get('title') or doc.get('source_name') or path.stem
                hint = doc.get('course') or doc.get('lecture_date') or 'Lecture'
                actions.append((f'Lecture: {title}', hint, lambda p=path: self._open_lecture_path(p)))
        except Exception:
            pass
        try:
            from annie.deadlines import DeadlineStore
            for d in DeadlineStore(DATA_DIR).load()[:5]:
                if d.get('status', 'open') == 'open':
                    actions.append((f"Deadline: {d.get('title', 'Task')}", d.get('course') or 'Deadline', lambda: self._switch_tab(9)))
        except Exception:
            pass
        for key, title, _swatch in STUDIO_THEME_LABELS:
            actions.append((f'Switch Theme: {title}', 'Appearance', lambda k=key: self._apply_studio_theme(k)))
        dialog = CommandPaletteDialog(actions, self)
        dialog.exec_()
        dialog.deleteLater()

    def _open_course_practice(self, source=None):
        from annie.gui.course_practice import CoursePracticeDialog
        if self._save_active_lecture():
            dialog = CoursePracticeDialog(DATA_DIR, self._lecture['id'], self)
            if source:
                dialog._source(source, source.name, 'file', True)
            dialog.exec_()
            dialog.deleteLater()

    def _open_annotations(self):
        from annie.gui.lecture_ink import AnnotationDialog
        if self._annotation_dialog is not None:
            self._annotation_dialog.raise_()
            self._annotation_dialog.activateWindow()
            return
        if self._lecture.get('title') == 'Untitled lecture' and not (
                self._transcript_segments or self._lecture.get('audio_path')):
            QMessageBox.information(self, 'Lecture annotations', 'Start recording or open a saved lecture first.')
            return
        try:
            dialog = AnnotationDialog(DATA_DIR, self._lecture['id'], self._annotation_time,
                                      self._annotation_position, self._seek_transcript,
                                      self.transcript_tools._play, self)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Lecture annotations', str(exc))
            return
        self._annotation_dialog = dialog
        dialog.finished.connect(self._annotations_closed)
        self.transcript_tools.position_changed.connect(dialog.update_position)
        dialog.show()

    def _annotations_closed(self, _result):
        self._annotation_dialog = None

    def _annotation_time(self):
        if self._capture_clock is not None:
            return max(0, monotonic() - self._capture_clock)
        if self._lecture.get('audio_path'):
            return self.transcript_tools.current_time()
        return None

    def _annotation_position(self):
        return self._annotation_time() or 0

    def _open_phone_inbox(self):
        from annie.gui.phone_inbox import PhoneInboxDialog
        dialog = PhoneInboxDialog(DATA_DIR, self)
        dialog.exec_()
        selected = dialog.selected
        dialog.deleteLater()
        if selected:
            action, path = selected
            if action == 'audio':
                self._import_audio_path(str(path))
            else:
                self._open_course_practice(path)

    def _open_app_activity(self):
        from annie.gui.app_activity import ActivityDialog
        import sqlite3
        try:
            dialog = ActivityDialog(self._activity, self.study_page.store, self)
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, 'Application activity', str(exc))
            return
        dialog.exec_()
        dialog.deleteLater()

    def _open_personal_budget(self):
        from annie.gui.personal_budget import BudgetDialog
        import sqlite3
        try:
            dialog = BudgetDialog(DATA_DIR, self)
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, 'Personal budget', str(exc))
            return
        dialog.exec_()
        dialog.deleteLater()

    def _export_calendar(self):
        import sqlite3
        from annie.schedule_export import export_calendar
        from annie.secure_storage import atomic_write
        first = self.timetable_view.monday
        weeks, accepted = QInputDialog.getInt(self, 'Export calendar',
            f'Weeks starting {first:%d %b %Y}. Includes local classes and open deadlines.', 4, 1, 16)
        if not accepted:
            return
        try:
            payload, count = export_calendar(DATA_DIR, first, weeks)
            if not count:
                QMessageBox.information(self, 'Export calendar', 'There are no local classes or deadlines in this range.')
                return
            path, _ = QFileDialog.getSaveFileName(self, 'Save calendar', f'studio-{first}.ics', 'iCalendar (*.ics)')
            if path:
                if Path(path).suffix.lower() != '.ics':
                    path += '.ics'
                atomic_write(path, payload)
                self.operation_status.setText(f'Exported {count} events. Import the .ics file in your calendar app.')
        except (OSError, sqlite3.Error, ValueError) as exc:
            QMessageBox.warning(self, 'Export calendar', str(exc))

    def _open_recording_setup(self):
        self._switch_tab(0)
        self.audio_source_picker.setFocus()

    def _snap_to_left(self):
        """Ease the workspace into a predictable split-screen geometry."""
        screen = QApplication.primaryScreen().availableGeometry()
        target_w = max(self.minimumWidth(), screen.width() // 2)
        target = screen.adjusted(0, 0, -(screen.width() - target_w), 0)
        if self.isMaximized():
            self.showNormal()
        if self._geometry_animation:
            self._geometry_animation.stop()
        animation = QPropertyAnimation(self, b"geometry", self)
        animation.setDuration(260)
        animation.setStartValue(self.geometry())
        animation.setEndValue(target)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        self._geometry_animation = animation

        animation.finished.connect(
            lambda: setattr(self, '_geometry_animation', None)
            if self._geometry_animation is animation else None
        )
        animation.start(QAbstractAnimation.DeleteWhenStopped)

    def _toggle_pin(self):
        """Toggles Always-on-Top so Workstation stays visible while browsing on right."""
        self._is_pinned = not self._is_pinned
        self._update_pin_style()
        if self._is_pinned:
            self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowStaysOnTopHint)
        self.show()

    def _update_pin_style(self):
        self.pin_btn.setText("On" if self._is_pinned else "Pin")
        self.pin_btn.setProperty("pinned", self._is_pinned)
        self.pin_btn.style().unpolish(self.pin_btn)
        self.pin_btn.style().polish(self.pin_btn)

    def _switch_tab(self, index: int):
        self.stack.setCurrentIndex(index)
        in_lecture = index in LECTURE_PAGES
        if in_lecture:
            self._last_lecture_page = index
        section_page = LECTURE_TOOLS_PAGE if index == 3 else index
        workspace = index
        for page, (bar, buttons) in self.sections.items():
            selected = section_page in buttons
            bar.setVisible(selected)
            if selected:
                workspace = page
            for tab, button in buttons.items():
                button.setChecked(tab == section_page)
        for page, button in self.workspace_buttons.items():
            button.setChecked(page == workspace)
        if hasattr(self, 'review_shortcut_btn'):
            self.review_shortcut_btn.setChecked(index == 10)
        self._refresh_chrome_icons()
        self._refresh_nav_badges()
        self._refresh_lecture_context_bar()
        self.bottom_panel.setVisible(index in (0, 2, 3))
        if hasattr(self, 'transcript_tools'):
            self.transcript_tools.setVisible(index == 1 or (index == 0 and self.width() >= 760))
        self._refresh_audio_controls()
        self._refresh_material_actions()
        if index == 5 and hasattr(self, 'study_page'):
            self.study_page.refresh_gpa()
        if index == 12:
            self.radar_page.reload()
        if index == 7:
            self.habits_page.reload()
        if index == 8:
            self.planner_page.reload()
        if index == 9:
            self.today_page.reload()
            self._refresh_due_cards()
        if index == 10:
            try:
                self.review_page.set_transcript(self._lecture.get('source_segments', self._transcript_segments),
                    course=self.subject_input.text().strip(), source_name=self._lecture_source_name,
                    lecture_date=self._lecture_date)
            except ValueError as exc:
                self.review_page.set_transcript([])
                self.review_page.status.setText(str(exc))
        if index == 6:
            self.gpa_page.reload()
        if index == 11:
            self.lab_page.set_study_action('')
            try:
                self.lab_page.set_transcript(self._lecture.get('source_segments', self._transcript_segments),
                    course=self.subject_input.text().strip(), source_name=self._lecture_source_name)
            except ValueError as exc:
                self.lab_page.set_transcript([])
                self.lab_page.status.setText(str(exc))
        self.gen_anki_btn.setVisible(index in (0, 2))
        self.export_btn.setVisible(index == 0)
        if index == HOME_PAGE and hasattr(self, 'home_page'):
            self.home_page.refresh_summary(DATA_DIR)
        if index == FLASHCARDS_PAGE and hasattr(self, 'flashcards_page'):
            self.flashcards_page.reload()
        if index == STUDENT_HUB_PAGE and hasattr(self, 'student_hub_page'):
            self.student_hub_page.reload()
        if index == 4:
            self.timetable_view._refresh()

    def _update_study_status(self, text):
        self.study_status_btn.setText(text)
        self.study_status_btn.setVisible(bool(text))

    def _open_study_lab(self, action_id):
        from annie.lecture_actions import ActionStore
        try:
            context = ActionStore().study_context(action_id)
            self._switch_tab(11)
            self.lab_page.set_transcript(context['segments'], context['course'], context['source_name'])
            self.lab_page.set_study_action(action_id)
            self.lab_page.status.setText('Source loaded from your approved study action. Generate a lab to review its assumptions.')
        except (ValueError, OSError) as exc:
            self.operation_status.setText(str(exc))

    def _show_lab_evidence(self, timestamp):
        spec = self.lab_page.current_spec
        if spec:
            self._open_evidence_source(spec.get('source_name'), timestamp)

    def _start_daily_study(self, subject):
        try:
            active = self.study_page.store.active()
            if active:
                if active['subject'] != subject:
                    answer = QMessageBox.question(self, 'Study session in progress',
                        f"You are currently studying {active['subject']}. Open that session before starting {subject}?",
                        QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
                    if answer != QMessageBox.Yes:
                        return
                self._switch_tab(5)
                return
            saved = self.study_page.store.add_subject(subject)
            self.study_page.store.start(saved['id'], sync=False)
            self.study_page._load_subjects(saved['id'])
            self.study_page._refresh()
            self._switch_tab(5)
        except (ValueError, OSError) as exc:
            self.operation_status.setText(str(exc))

    def _open_moodle_setup(self):
        from annie.gui.moodle_setup import MoodleSetup
        MoodleSetup(self).exec_()

    def _open_deadline_inbox(self):
        from annie.gui.deadline_inbox import DeadlineInbox
        dialog = DeadlineInbox(self)
        if hasattr(dialog, 'saved_changed'):
            dialog.saved_changed.connect(self.today_page.reload)
            dialog.saved_changed.connect(self.review_page.reload)
        dialog.exec_()
        self.today_page.reload()

    def _open_studio_setup(self):
        if self._recording or self.has_running_jobs():
            QMessageBox.information(self, 'Work in progress', 'Finish the current recording or background task before changing accounts.')
            return
        from annie.gui.studio_setup import StudioSetup
        if StudioSetup(self).exec_() == QDialog.Accepted:
            self.timetable_view._cache.clear()
            self.timetable_view._refresh(force=True)
            self.study_page.sync_pending()
            self.settings_changed.emit()

    def _transcribing(self):
        return bool(self.worker and (self.worker.isRunning() or self.worker in self._jobs))

    def _open_audio_setup(self, _checked=False, *, models=False):
        if self._transcribing():
            self.operation_status.setText('Finish the recording or import before opening audio setup.')
            return
        if self._audio_setup is None:
            from annie.gui.audio_setup import AudioSetup
            self._audio_setup = AudioSetup(DATA_DIR, self)
            self._audio_setup.speaker_model_changed.connect(self._select_speaker_model)
            self._audio_setup.busy_changed.connect(self._refresh_audio_controls)
        if not self._audio_setup.task:
            from annie.config import WHISPER_MODEL
            self._audio_setup.configure(self.audio_source_picker.currentData() or 'default',
                self.audio_source_picker.currentText(), WHISPER_MODEL, self._diarization_model, show_models=models)
        self._audio_setup.open()

    def _select_speaker_model(self, model):
        from annie.secure_storage import atomic_write
        self._diarization_model = model
        try:
            atomic_write(DATA_DIR / 'speaker-model-folder.txt', model.encode('utf-8'))
        except OSError:
            self._audio_setup.speaker_status.setText('Ready for this session. The folder preference could not be saved.')
        self._refresh_speaker_controls()

    def _open_profile_folder(self, name):
        from pathlib import Path
        from PyQt5.QtCore import QUrl
        from PyQt5.QtGui import QDesktopServices
        from annie.paths import DATA_DIR
        folder = Path(DATA_DIR) / name
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                raise OSError('Windows or macOS could not open the folder.')
        except OSError as exc:
            QMessageBox.warning(self, 'Open folder', str(exc))

    @staticmethod
    def _new_lecture(source, course='', day=None, audio=''):
        return {'id': uuid.uuid4().hex, 'source_name': source, 'title': source,
                'course': course, 'lecture_date': day.isoformat() if day else None,
                'audio_path': audio, 'segments': [], 'complete': False}

    def _lecture_edited(self, *_):
        self._set_lecture_save_status('Unsaved changes')
        self._refresh_material_actions()
        self._lecture_timer.start()

    def _set_lecture_save_status(self, text):
        self.lecture_save_status.setText(text)
        self.transcript_save_status.setText(text)
        self.transcript_save_status.setVisible(bool(text))

    def _snapshot_lecture(self):
        values = {name: editor.toPlainText() for name, editor in (
            ('scratchpad', self.user_scratchpad), ('notes', self.notes_area), ('cards', self.flashcards_area))}
        previous = {name: self._lecture.get(name, '') for name in values}
        if previous != values and any(previous.values()):
            self._add_lecture_revision(previous)
        self._lecture.update(values, course=self.subject_input.text().strip(), segments=self._transcript_segments)

    def _add_lecture_revision(self, previous):
        history = self._lecture.setdefault('revisions', [])
        history.append({'saved_at': datetime.datetime.now().isoformat(timespec='seconds'), **previous})
        del history[:-25]

    def _persist_lecture(self, document):
        try:
            save_lecture(DATA_DIR, document)
            return True
        except (OSError, ValueError, TypeError) as exc:
            self.operation_status.setText(f'Lecture could not be saved: {exc}')
            return False

    def _save_active_lecture(self):
        self._lecture_timer.stop()
        self._snapshot_lecture()
        if not any(self._lecture.get(key) for key in ('segments', 'audio_path', 'notes', 'scratchpad', 'cards', 'chat', 'past_chats', 'bookmarks')) and self._lecture['title'] == 'Untitled lecture':
            self._set_lecture_save_status('')
            return True
        saved = self._persist_lecture(self._lecture)
        self._set_lecture_save_status('Saved locally' if saved else 'Changes not saved')
        self._refresh_lecture_context_bar()
        self._refresh_nav_badges()
        return saved

    def _activate_lecture(self, document):
        if not self._save_active_lecture():
            return False
        if document['id'] != self._lecture['id'] and self._annotation_dialog is not None:
            self._annotation_dialog.close()
        self._open_lectures[self._lecture['id']] = self._lecture
        self._set_lecture_save_status('Saved locally' if 'version' in document else '')
        self._lecture = document = self._open_lectures.setdefault(document['id'], document)
        self._lecture.setdefault('title', document['source_name'])
        self._lecture_source_name = document['source_name']
        self._lecture_date = datetime.date.fromisoformat(document['lecture_date']) if document.get('lecture_date') else None
        self._transcript_segments = document['segments']
        self.transcript_navigation.close_search()
        self.transcript_navigation.track_playback(None)
        self.speaker_panel.filters.blockSignals(True)
        self.speaker_panel.filters.setCurrentIndex(0)
        self.speaker_panel.filters.blockSignals(False)
        self.subject_input.setText(document.get('course', ''))
        for name, editor in (('scratchpad', self.user_scratchpad), ('notes', self.notes_area), ('cards', self.flashcards_area)):
            blocked = editor.blockSignals(True)
            editor.setPlainText(document.get(name, ''))
            editor.blockSignals(blocked)
        self._render_transcript()
        self._render_chat()
        self.transcript_tools.display(document)
        self.transcript_navigation.track_playback(self.transcript_tools.current_time())
        self._refresh_speaker_controls()
        self._refresh_flashcard_preview()
        self._refresh_lecture_context_bar()
        self._refresh_nav_badges()
        return True

    def _open_library(self):
        if self.worker and (self.worker.isRunning() or self.worker in self._jobs):
            self.operation_status.setText('Finish transcription before opening another lecture.')
            return
        if not self._save_active_lecture():
            return
        dialog = LectureLibrary(DATA_DIR, self)
        apply_theme(dialog)
        if dialog.exec_() == QDialog.Accepted:
            path, start = dialog.selected
            self._open_lecture_path(path, start)

    def _open_saved_transcript(self):
        if self.worker and (self.worker.isRunning() or self.worker in self._jobs):
            self.operation_status.setText('Finish transcription before opening another lecture.')
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Open saved transcript', str(DATA_DIR / 'transcripts'), 'Lecture transcript (*.json)')
        if path:
            self._open_lecture_path(path)

    def _open_lecture_path(self, path, start=None):
        try:
            if self._activate_lecture(load_transcript(path)):
                self._switch_tab(1)
                if start is not None:
                    self._seek_transcript(start)
                return True
        except (ValueError, OSError) as exc:
            self.operation_status.setText(str(exc))
        return False

    def _edit_lecture_details(self):
        self._snapshot_lecture()
        dialog = LectureDetails(self._lecture, self)
        apply_theme(dialog)
        if dialog.exec_() == QDialog.Accepted:
            self._lecture.update(dialog.values)
            self.subject_input.setText(dialog.values['course'])
            raw_date = dialog.values['lecture_date']
            self._lecture_date = datetime.date.fromisoformat(raw_date) if raw_date else None
            self.transcript_tools.display(self._lecture)
            self._save_active_lecture()

    def _restore_lecture_revision(self):
        self._save_active_lecture()
        history = self._lecture.get('revisions', [])
        labels = [f"{i+1}. {row['saved_at']}" for i, row in enumerate(history)]
        if not labels:
            self.operation_status.setText('This lecture has no previous saved edits.')
            return
        choice, confirmed = QInputDialog.getItem(self, 'Lecture history', 'Restore a version', labels, len(labels)-1, False)
        if not confirmed:
            return
        revision = history[labels.index(choice)]
        for name, editor in (('scratchpad', self.user_scratchpad), ('notes', self.notes_area), ('cards', self.flashcards_area)):
            if name in revision:
                editor.setPlainText(revision[name])
        if 'segments' in revision:
            self._add_lecture_revision({'segments': [dict(item) for item in self._transcript_segments],
                                        'speaker_names': dict(self._lecture.get('speaker_names', {}))})
            self._transcript_segments[:] = deepcopy(revision['segments'])
            self._lecture['speaker_names'] = dict(revision.get('speaker_names', {}))
            self._lecture['speaker_reviewed'] = True
            self._render_transcript()
        self._save_active_lecture()

    def _build_chat_tab(self) -> QWidget:
        box = QWidget()
        vbox = QVBoxLayout(box)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(10)

        settings = QHBoxLayout()
        self.use_chat_source = QCheckBox('Include this lecture in the next request')
        settings.addWidget(self.use_chat_source, 1)
        restore_chat = QPushButton('Conversations…')
        restore_chat.clicked.connect(self._restore_chat)
        settings.addWidget(restore_chat)
        clear_chat = QPushButton('New conversation')
        clear_chat.clicked.connect(self._new_chat)
        settings.addWidget(clear_chat)
        vbox.addLayout(settings)
        self.chat_history = QTextEdit()
        self.chat_history.setReadOnly(True)
        self.chat_history.setPlaceholderText("Think it through with Annie.\n\nAsk for an explanation, work through a problem, or explore a new idea.")
        vbox.addWidget(self.chat_history, 1)

        in_row = QHBoxLayout()
        in_row.setSpacing(8)

        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Ask a question…")
        self.chat_input.returnPressed.connect(self._send_chat)
        in_row.addWidget(self.chat_input, 1)

        send_btn = self.send_chat_btn = role(QPushButton("Send"), "primary")
        send_btn.setFixedHeight(36)
        send_btn.clicked.connect(self._send_chat)
        in_row.addWidget(send_btn)

        vbox.addLayout(in_row)
        return box

    def _load_classes(self):
        self.timetable_view.events_loaded.connect(self._populate_classes)
        QTimer.singleShot(0, self.timetable_view._refresh)

    def _populate_classes(self, events):
        from annie.gui.week_calendar import TZ
        today = datetime.datetime.now(TZ).date()
        selected = self.class_picker.currentData()
        self.class_picker.blockSignals(True)
        self.class_picker.clear()
        self.class_picker.addItem("Select a class", "")
        for event in events:
            try:
                if event.get('extendedProperties', {}).get('private', {}).get('annieStudySession'):
                    continue
                raw = event.get('start', {}).get('dateTime')
                if not raw:
                    continue
                start = datetime.datetime.fromisoformat(raw.replace('Z', '+00:00'))
                start = start.replace(tzinfo=TZ) if start.tzinfo is None else start.astimezone(TZ)
                if start.date() != today:
                    continue
                title = event.get('summary') or 'Class'
                self.class_picker.addItem(f'[{start:%H:%M}] {title}', title)
            except (TypeError, ValueError):
                continue
        index = self.class_picker.findData(selected)
        self.class_picker.setCurrentIndex(max(0, index))
        self.class_picker.blockSignals(False)

    def _on_class_picked(self, index: int):
        val = self.class_picker.itemData(index)
        if val:
            self.subject_input.setText(val)

    def _on_timetable_class_selected(self, title: str):
        self.subject_input.setText(title)
        self._switch_tab(0)

    def _build_notes_fusion_tab(self) -> QWidget:
        self.notes_splitter = QSplitter(Qt.Horizontal)
        self.notes_splitter.setChildrenCollapsible(False)
        self.notes_splitter.setHandleWidth(9)

        # Left column: Study Notes card + collapsible Your highlights inset card
        notes_panel = role(QFrame(), 'notesOutput')
        left_col = QVBoxLayout(notes_panel)
        left_col.setContentsMargins(15, 13, 15, 13)
        left_col.setSpacing(8)

        heading = QHBoxLayout()
        heading.setSpacing(6)
        heading.addWidget(label('Study Notes', 'section'), 1)
        extract_btn = role(QPushButton("Extract actions"), "quiet")
        extract_btn.setToolTip("Review extracted deadlines and study actions from this lecture")
        extract_btn.clicked.connect(lambda: self._switch_tab(10))
        heading.addWidget(extract_btn)
        self.notes_make_cards_btn = role(QPushButton("Make cards"), "quiet")
        self.notes_make_cards_btn.clicked.connect(self._generate_anki)
        heading.addWidget(self.notes_make_cards_btn)
        self.notes_to_card_btn = role(QPushButton("→ Card"), "quiet")
        self.notes_to_card_btn.setToolTip("Turn highlighted note text into a flashcard")
        self.notes_to_card_btn.clicked.connect(self._create_card_from_note_selection)
        heading.addWidget(self.notes_to_card_btn)
        self.fuse_btn = QPushButton("Create study notes")
        self.fuse_btn.clicked.connect(self._fuse_notes)
        self.fuse_btn.setToolTip("Combine your highlights with the lecture transcript")
        heading.addWidget(self.fuse_btn)
        left_col.addLayout(heading)

        self.highlights_box = role(QFrame(), 'insetCard')
        hb_col = QVBoxLayout(self.highlights_box)
        hb_col.setContentsMargins(10, 7, 10, 7)
        hb_col.setSpacing(4)
        hb_head = QHBoxLayout()
        hb_head.addWidget(label('YOUR HIGHLIGHTS & SCRATCHPAD', 'eyebrow'), 1)
        self._hl_toggle = role(QPushButton('Hide ▴'), 'quiet')
        self._hl_toggle.setCheckable(True)
        self._hl_toggle.setChecked(True)
        self._hl_toggle.setFixedHeight(22)
        hb_head.addWidget(self._hl_toggle)
        hb_col.addLayout(hb_head)

        self.user_scratchpad = role(QTextEdit(), "paper")
        self.user_scratchpad.setAccessibleName("Your lecture highlights")
        self.user_scratchpad.setPlaceholderText('Add key ideas, questions, or reminders…')
        self.user_scratchpad.setMinimumHeight(40)
        self.user_scratchpad.setMaximumHeight(92)
        hb_col.addWidget(self.user_scratchpad)
        self._hl_toggle.toggled.connect(lambda checked: (
            self.user_scratchpad.setVisible(checked),
            self._hl_toggle.setText('Hide ▴' if checked else 'Show ▾'),
        ))
        left_col.addWidget(self.highlights_box)

        self.notes_area = role(QTextEdit(), "paper")
        self.notes_area.setAcceptRichText(False)
        self.notes_area.setAccessibleName("Generated study notes")
        self.notes_area.setPlaceholderText('Create study notes from your transcript or highlights, or write your own.')
        self.notes_area.setMinimumSize(100, 80)
        left_col.addWidget(self.notes_area, 1)
        self.notes_splitter.addWidget(notes_panel)

        # Right column: Live Calm Glass Transcript cards (1-to-1 HTML layout)
        tr_panel = role(QFrame(), 'panel')
        tr_col = QVBoxLayout(tr_panel)
        tr_col.setContentsMargins(14, 13, 14, 13)
        tr_col.setSpacing(8)

        tr_top = QHBoxLayout()
        tr_top.setSpacing(6)
        self._split_speaker_box = QHBoxLayout()
        self._split_speaker_box.setContentsMargins(0, 0, 0, 0)
        self._split_speaker_box.setSpacing(5)
        self._split_speaker_filter = 'all'
        tr_top.addLayout(self._split_speaker_box)
        tr_top.addStretch(1)
        self.split_search_input = QLineEdit()
        self.split_search_input.setPlaceholderText('Search transcript…')
        self.split_search_input.setFixedHeight(28)
        self.split_search_input.setMinimumWidth(135)
        self.split_search_input.setMaximumWidth(185)
        self.split_search_input.textChanged.connect(lambda _t: self._sync_split_transcript())
        tr_top.addWidget(self.split_search_input)
        full_tr = role(QPushButton('Full ↗'), 'quiet')
        full_tr.setFixedHeight(28)
        full_tr.setToolTip('Open full-screen transcript editor (F2 edit, Ctrl+F)')
        full_tr.clicked.connect(lambda: self._switch_tab(1))
        tr_top.addWidget(full_tr)
        tr_col.addLayout(tr_top)

        self.split_transcript_list = QListWidget()
        self.split_transcript_list.setFrameShape(QFrame.NoFrame)
        self.split_transcript_list.setWordWrap(True)
        self.split_transcript_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.split_transcript_list.setItemDelegate(TranscriptCardDelegate(self.split_transcript_list))
        self.split_transcript_list.itemClicked.connect(self._on_split_card_clicked)
        self.split_transcript_list.itemDoubleClicked.connect(self._on_split_card_double_clicked)
        tr_col.addWidget(self.split_transcript_list, 1)

        self.split_transcript_empty = label('Record a lecture or open one from Library to inspect timestamped transcript cards side-by-side.', 'muted')
        self.split_transcript_empty.setWordWrap(True)
        tr_col.addWidget(self.split_transcript_empty)

        self.notes_splitter.addWidget(tr_panel)
        self.notes_splitter.setSizes([500, 500])
        return self.notes_splitter

    def _set_split_speaker(self, speaker_key):
        self._split_speaker_filter = speaker_key
        if hasattr(self, 'speaker_panel'):
            idx = self.speaker_panel.filters.findData(speaker_key)
            if idx >= 0:
                self.speaker_panel.filters.setCurrentIndex(idx)
                return
        self._sync_split_transcript()

    def _sync_split_speakers(self):
        if not hasattr(self, '_split_speaker_box'):
            return
        while self._split_speaker_box.count():
            item = self._split_speaker_box.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        displays = self._lecture.get('speaker_names', {})
        speakers = []
        for seg in self._transcript_segments:
            sp = seg.get('speaker', '')
            if sp and sp not in speakers:
                speakers.append(sp)
        items = [('All speakers', 'all')]
        for sp in speakers[:2]:
            items.append((str(displays.get(sp, sp))[:16], f'speaker:{sp}'))
        cur = self.speaker_panel.filters.currentData() or 'all'
        for txt, val in items:
            b = role(QPushButton(txt.replace('&', '&&')), 'chip')
            b.setCheckable(True)
            b.setChecked(val == cur)
            b.setFixedHeight(26)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=val: self._set_split_speaker(v))
            self._split_speaker_box.addWidget(b)

    def _sync_split_transcript(self, play_sec=None):
        if not hasattr(self, 'split_transcript_list'):
            return
        self._sync_split_speakers()
        self.split_transcript_list.clear()
        displays = self._lecture.get('speaker_names', {})
        bookmarks = {round(float(m.get('start', -1)), 1): m.get('title', 'Bookmark')
                     for m in (self._lecture.get('bookmarks') or ())}
        q = self.split_search_input.text().strip().casefold() if hasattr(self, 'split_search_input') else ''
        kind, selected = self.speaker_panel.selection()

        shown = 0
        for seg in self._transcript_segments[:250]:
            identity = seg.get('speaker', '')
            speaker = displays.get(identity, identity)
            text = (seg.get('edited_text') or seg.get('text') or '').strip()
            if (kind == 'speaker' and identity != selected or kind == 'uncertain' and identity
                    or kind == 'overlap' and seg.get('id') not in self._overlap_rows):
                continue
            if q and q not in text.casefold() and q not in speaker.casefold():
                continue
            start = float(seg.get('start', 0))
            end = float(seg.get('end', start + 1))
            active = (play_sec is not None and start <= play_sec < end)
            bm = bookmarks.get(round(start, 1), '')
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, {
                'time': playback_time(start),
                'sec': start,
                'speaker': speaker,
                'bookmark': bm,
                'text': text,
                'segment': seg,
                'active': active,
            })
            self.split_transcript_list.addItem(item)
            shown += 1

        self.split_transcript_list.setVisible(bool(shown))
        self.split_transcript_empty.setVisible(not bool(shown))

    def _highlight_split_playback(self, seconds):
        if not hasattr(self, 'split_transcript_list') or not self.split_transcript_list.isVisible():
            return
        for i in range(self.split_transcript_list.count()):
            it = self.split_transcript_list.item(i)
            data = dict(it.data(Qt.UserRole) or {})
            seg = data.get('segment') or {}
            act = bool(seconds is not None and seg.get('start', 0) <= seconds < seg.get('end', 0))
            if data.get('active') != act:
                data['active'] = act
                it.setData(Qt.UserRole, data)
        self.split_transcript_list.viewport().update()

    def _on_split_card_clicked(self, item):
        data = item.data(Qt.UserRole) or {}
        sec = data.get('sec')
        if sec is not None:
            exact = next((r for r in self._transcript_ranges if r[2]['start'] == sec), None)
            if exact:
                cursor = self.transcript_area.textCursor()
                cursor.setPosition(exact[0])
                cursor.setPosition(exact[1], QTextCursor.KeepAnchor)
                self.transcript_area.setTextCursor(cursor)
            if self.transcript_tools.play.isEnabled():
                self.transcript_tools.play_at(sec)

    def _on_split_card_double_clicked(self, item):
        data = item.data(Qt.UserRole) or {}
        seg = data.get('segment')
        if seg and not self._transcribing():
            self._edit_passage(seg)

    def _apply_responsive_layout(self):
        if not hasattr(self, "notes_splitter"):
            return
        compact = self.width() < 900
        wide_cmd = self.width() >= 960
        show_extras = self.width() >= 760
        collapsed_rail = (not compact) and self._rail_collapsed

        self.header_panel.setFixedHeight(50 if compact else 56)
        self.cmd_trigger.setVisible(wide_cmd)
        self.local_badge.setVisible(show_extras)
        self.phone_btn.setVisible(show_extras)
        self.phone_btn.setText('Phone' if self.width() >= 1060 else '')
        self.top_record_btn.setVisible((not compact) and (not self._recording_session))
        self.rail_toggle_btn.setVisible(not compact)
        if hasattr(self, 'lecture_buttons'):
            for key, full_t, short_t in (
                (0, 'Notes + Transcript', 'Notes'),
                (1, 'Full Transcript', 'Transcript'),
                (10, 'Review actions', 'Review'),
            ):
                if key in self.lecture_buttons:
                    self.lecture_buttons[key].setText(short_t if compact else full_t)
        if hasattr(self, 'study_buttons'):
            for key, full_t, short_t in (
                (5, 'Timer && GPA', 'Timer'),
                (STUDENT_HUB_PAGE, 'Exams && Insights', 'Insights'),
            ):
                if key in self.study_buttons:
                    self.study_buttons[key].setText(short_t if compact else full_t)
        show_prayer = (not compact) and (not collapsed_rail)
        self.prayer_mini_card.setVisible(show_prayer)
        self.sidebar_divider.setVisible(not compact)
        if hasattr(self, 'prayer_collapsed_btn'):
            self.prayer_collapsed_btn.setVisible((not compact) and collapsed_rail)
        if hasattr(self, 'recording_saving_lbl'):
            self.recording_saving_lbl.setVisible(self.width() >= 1080)
        if hasattr(self, 'review_shortcut_btn'):
            self.review_shortcut_btn.setVisible(not compact)
            self.review_shortcut_btn.setText('' if collapsed_rail else 'Review')
        if hasattr(self, 'lecture_context_bar'):
            idx = self.stack.currentIndex()
            tools_visible = hasattr(self, 'transcript_tools') and (idx == 1 or (idx == 0 and self.width() >= 760))
            self.lecture_context_bar.setVisible((idx in LECTURE_PAGES) and (not tools_visible) and (self.width() >= 760))
        if hasattr(self, 'transcript_tools'):
            idx = self.stack.currentIndex()
            self.transcript_tools.setVisible(idx == 1 or (idx == 0 and self.width() >= 760))
        if hasattr(self, 'flashcard_preview_box'):
            self._refresh_flashcard_preview()

        for index, title, _icon_name in self._nav_meta:
            btn = self.workspace_buttons[index]
            if compact:
                btn.setText(title.split(' && ')[0])
                btn.setIconSize(QSize(0, 0))
            elif collapsed_rail:
                btn.setText('')
                btn.setIconSize(QSize(18, 18))
            else:
                btn.setText(title)
                btn.setIconSize(QSize(17, 17))

        self.content_layout.setContentsMargins(*((12, 10, 12, 10) if compact else (20, 16, 20, 14)))
        self.content_layout.setSpacing(8 if compact else 10)
        self.recording_panel.setMinimumHeight(68 if compact else 76)
        self.nav_layout.setContentsMargins(8, 6 if compact else 12, 8, 6 if compact else 10)
        self.signal_widget.setFixedWidth(40 if compact else 54)
        self.gpa_page.set_compact(self.width() < 760)
        self.audio_source_picker.setToolTip(self.audio_source_picker.currentText())
        self.workspace_body.setDirection(QBoxLayout.TopToBottom if compact else QBoxLayout.LeftToRight)
        self.nav_layout.setDirection(QBoxLayout.LeftToRight if compact else QBoxLayout.TopToBottom)
        if self.navigation.property('compact') != compact:
            self.navigation.setProperty('compact', compact)
            self.navigation.style().unpolish(self.navigation)
            self.navigation.style().polish(self.navigation)
        rail_w = 66 if collapsed_rail else 228
        self.navigation.setMinimumWidth(0 if compact else rail_w)
        self.navigation.setMaximumWidth(16777215 if compact else rail_w)
        self.navigation.setMaximumHeight(54 if compact else 16777215)
        orientation = Qt.Vertical if self.width() < 800 and self.height() >= 700 else Qt.Horizontal
        if self.notes_splitter.orientation() != orientation:
            self.notes_splitter.setOrientation(orientation)
            self.notes_splitter.setSizes([500, 500])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_responsive_layout()

    def showEvent(self, event):
        super().showEvent(event)
        self._activity.resume()
        if sys.platform == 'darwin' and not self.testAttribute(Qt.WA_DontShowOnScreen):
            from annie.macos_support import set_studio_visible
            set_studio_visible(True)
        if hasattr(self, 'study_page') and self.study_page._stopping:
            self.study_page.resume_background()
        if not self.isMinimized() and self._mini_dock is not None:
            self._mini_dock.hide_immediately()
        if self._entrance_played or self.testAttribute(Qt.WA_DontShowOnScreen):
            return
        self._entrance_played = True
        self.setWindowOpacity(0.0)
        animation = QPropertyAnimation(self, b"windowOpacity", self)
        animation.setDuration(220)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        self._window_animation = animation

        animation.finished.connect(
            lambda: setattr(self, '_window_animation', None)
            if self._window_animation is animation else None
        )
        animation.start(QAbstractAnimation.DeleteWhenStopped)

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QEvent.WindowStateChange and self.isMinimized()
                and hasattr(self, '_mini_dock')):
            self._restore_maximized = bool(event.oldState() & Qt.WindowMaximized)
            QTimer.singleShot(0, self._show_mini_dock)

    def _ensure_mini_dock(self):
        if self._mini_dock is None:
            from annie.gui.studio_dock import StudioDock
            self._mini_dock = StudioDock()
            self._mini_dock.restore_requested.connect(self._restore_from_dock)
            self.meeting_state_changed.connect(self._mini_dock.set_recording)
            self.signal_widget.level_changed.connect(self._mini_dock.meter.update_level)
            if hasattr(self, 'study_page'):
                self.study_page.focus_state_changed.connect(self._mini_dock.set_focus_state)
                self._mini_dock.focus_toggle_requested.connect(self.study_page.toggle_pause_resume)
                self._mini_dock.ambient_toggle_requested.connect(self.study_page.toggle_ambient)
                self._mini_dock.set_focus_state(self.study_page.current_focus_state())
        return self._mini_dock

    def _set_dock_style(self, style_key):
        from annie import config as cfg
        cfg.DOCK_STYLE = style_key
        try:
            cfg.save_settings()
        except Exception:
            pass
        if hasattr(self, 'dock_settings_card'):
            self.dock_settings_card.set_active_dock_style(style_key)
        if self._mini_dock is not None:
            self._mini_dock.set_dock_style(style_key)

    def _set_dock_icon_style(self, icon_key):
        from annie import config as cfg
        cfg.DOCK_ICON_STYLE = icon_key
        try:
            cfg.save_settings()
        except Exception:
            pass
        if hasattr(self, 'dock_settings_card'):
            self.dock_settings_card.set_active_icon_style(icon_key)
        if self._mini_dock is not None:
            self._mini_dock.set_icon_style(icon_key)

    def _preview_floating_dock(self):
        dock = self._ensure_mini_dock()
        dock.set_recording(self._recording)
        if hasattr(self, 'study_page'):
            dock.set_focus_state(self.study_page.current_focus_state())
        dock.present(self.screen())

    def _show_mini_dock(self):
        # A queued minimize may have been cancelled by an immediate restore.
        if not self.isMinimized():
            return
        dock = self._ensure_mini_dock()
        screen = self.screen()
        self.hide()
        if sys.platform == 'darwin':
            from annie.macos_support import set_accessory_mode
            set_accessory_mode()
        dock.set_recording(self._recording)
        if hasattr(self, 'study_page'):
            dock.set_focus_state(self.study_page.current_focus_state())
        dock.present(screen)

    def _restore_from_dock(self):
        def restore():
            if not self.isVisible() or self.isMinimized():
                if self._restore_maximized:
                    self.showMaximized()
                else:
                    self.showNormal()
            self.raise_()
            self.activateWindow()

        if self._mini_dock is not None:
            self._mini_dock.dismiss_animated(restore)

    def _set_record_button_state(self, state):
        self.record_btn.setProperty("state", state)
        self.record_btn.style().unpolish(self.record_btn)
        self.record_btn.style().polish(self.record_btn)
        self.record_btn.update()

    def _fuse_notes(self):
        transcript = self._last_transcript or self.transcript_area.toPlainText().strip()
        user_notes = self.user_scratchpad.toPlainText().strip()

        if not transcript and not user_notes:
            QMessageBox.information(self, "No Content", "Please record lecture audio or type your notes first.")
            return

        self.fuse_btn.setEnabled(False)
        self.fuse_btn.setText("Creating notes…")

        subj = self.subject_input.text().strip()
        self._fusion_thread = NoteFusionThread(transcript=transcript, context=subj, user_notes=user_notes, template="lecture")
        document = self._lecture
        expected = self.notes_area.toPlainText()
        self._fusion_thread.finished.connect(lambda text: self._on_fusion_finished(text, document, expected))
        self._fusion_thread.error.connect(self._on_fusion_error)
        self._start_job(self._fusion_thread)

    def _on_fusion_finished(self, notes_text: str, document=None, expected=None):
        self.fuse_btn.setText("Create study notes")
        self._store_generated('notes', notes_text, document, expected=expected)

    def _store_generated(self, key, text, document=None, *, expected=None):
        document = self._lecture if document is None else document
        visible = document is self._lecture
        value = text.strip()
        if visible:
            self._snapshot_lecture()
        previous = document.get(key, '')
        if expected is not None and previous != expected:
            history = document.setdefault('revisions', [])
            history.append({'saved_at': datetime.datetime.now().isoformat(timespec='seconds'), key: value})
            del history[:-25]
            self._persist_lecture(document)
            if visible:
                self.operation_status.setText('Your edits were kept. The generated version is in lecture history.')
            return
        if visible:
            editor = self.notes_area if key == 'notes' else self.flashcards_area
            editor.setPlainText(value)
            self._save_active_lecture()
        else:
            previous = document.get(key)
            if previous and previous != text.strip():
                history = document.setdefault('revisions', [])
                history.append({'saved_at': datetime.datetime.now().isoformat(timespec='seconds'), key: previous})
                del history[:-25]
            document[key] = text.strip()
            self._persist_lecture(document)

    def _on_fusion_error(self, err: str):
        self.fuse_btn.setText("Create study notes")
        self.operation_status.setText(f"Study notes could not be generated: {err}")

    def _toggle_recording(self):
        if self._recording:
            # Stop
            self.worker.user_notes = self.user_scratchpad.toPlainText().strip()
            self.worker.stop()
            self._recording = False
            self.signal_widget.set_active(False)
            self._set_capture_status('Stopping input…')
            self.meeting_state_changed.emit(False)
            self._refresh_audio_controls()
        else:
            if self._transcribing() or (self._audio_setup and self._audio_setup.task):
                return
            from annie.planner import TZ
            now = datetime.datetime.now(TZ)
            source_name = f"Lecture {now:%Y-%m-%d %H:%M} · {uuid.uuid4().hex[:8]}"
            if not self._activate_lecture(self._new_lecture(source_name, self.subject_input.text().strip(), now.date())):
                return

            self._set_capture_status('Opening audio source…')
            self.operation_status.setText('Processing · Preparing transcription')

            subject = self.subject_input.text().strip()
            user_notes = self.user_scratchpad.toPlainText().strip()
            selected_audio_dev = self.audio_source_picker.currentData()
            if selected_audio_dev is None:
                selected_audio_dev = "default"
            from annie.meeting import WhisperMeetingWorker
            from annie.config import WHISPER_MODEL
            self.worker = WhisperMeetingWorker(device=selected_audio_dev, model_name=WHISPER_MODEL, subject_context=subject, user_notes=user_notes)
            self.worker.transcript_updated.connect(self._on_transcript)
            self.worker.summary_ready.connect(self._on_summary)
            self.worker.status_changed.connect(self._on_worker_status)
            self._connect_transcription_events(self.worker)
            if hasattr(self.worker, 'audio_level'):
                self.worker.audio_level.connect(self.signal_widget.update_audio_level)
            if hasattr(self.worker, 'capture_finished'):
                self.worker.capture_started.connect(self._on_capture_started)
                self.worker.capture_finished.connect(self._on_capture_finished)
                self.worker.backlog_updated.connect(self._on_backlog)
                self.worker.recording_saved.connect(self._on_recording_saved)
            self._recording = True
            self._recording_session = True
            self.meeting_state_changed.emit(True)
            self._start_job(self.worker)
            self._refresh_audio_controls()
            self.stop_recording_btn.setFocus()

    def _import_audio(self):
        if self._transcribing() or (self._audio_setup and self._audio_setup.task):
            self.operation_status.setText("Finish the current audio task first.")
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Audio File", "", "Audio & Video (*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.webm *.mp4);;All Files (*)"
        )
        if not file_path:
            return
        self._import_audio_path(file_path)

    def _import_audio_path(self, file_path):
        if self._transcribing() or (self._audio_setup and self._audio_setup.task):
            self.operation_status.setText('Finish the current audio task first.')
            return
        source_name = f"{os.path.basename(file_path)} · {uuid.uuid4().hex[:8]}"
        if not self._activate_lecture(self._new_lecture(source_name, self.subject_input.text().strip(), audio=file_path)):
            return

        subj = self.subject_input.text().strip()
        user_notes = self.user_scratchpad.toPlainText().strip()
        from annie.meeting import AudioFileMeetingWorker
        from annie.config import WHISPER_MODEL
        self.worker = AudioFileMeetingWorker(file_path=file_path, model_name=WHISPER_MODEL, subject_context=subj, user_notes=user_notes)
        self.worker.transcript_updated.connect(self._on_transcript)
        self.worker.summary_ready.connect(self._on_summary)
        self.worker.status_changed.connect(self._on_worker_status)
        self._connect_transcription_events(self.worker)
        self._set_capture_status('')
        self.operation_status.setText('Processing · Preparing imported audio')
        self._start_job(self.worker)
        self._switch_tab(1)

    def _import_slide(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Slide / Blackboard Photo", "", "Image Files (*.png *.jpg *.jpeg *.webp *.bmp);;All Files (*)"
        )
        if not file_path:
            return

        subj = self.subject_input.text().strip()
        self._slide_thread = SlideVisionThread(file_path, subj)
        document = self._lecture
        self._slide_thread.finished.connect(lambda path, text: self._on_slide_finished(path, text, document))
        self._slide_thread.error.connect(self._on_slide_error)
        self._start_job(self._slide_thread)

    def _on_slide_finished(self, p, text, document=None):
        document = self._lecture if document is None else document
        block = f"\n\nSLIDE / WHITEBOARD ANALYSIS ({os.path.basename(p)})\n{text}\n"
        current = self.notes_area.toPlainText() if document is self._lecture else document.get('notes', '')
        self._store_generated('notes', current + block, document)
        if document is self._lecture:
            self.operation_status.setText("Slide analysis added to study notes.")
            self._switch_tab(0)

    def _on_slide_error(self, err):
        self.operation_status.setText(f"Slide analysis failed: {err}")

    def _create_exam_prep_guide(self):
        if self._recording:
            QMessageBox.information(
                self,
                "Work in progress",
                "Stop the current recording before creating a prep guide.",
            )
            return
        current_prep = getattr(self, '_prep_thread', None)
        if current_prep and current_prep.isRunning():
            QMessageBox.information(
                self,
                "Prep guide in progress",
                "A preparation guide is already being created. Progress is shown above the workspace.",
            )
            return

        assessment_type, accepted = QInputDialog.getItem(
            self,
            "Create exam prep guide",
            "Assessment type:",
            ("Quiz", "Midterm", "Final"),
            0,
            False,
        )
        if not accepted:
            return

        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            f"Select materials for {assessment_type}",
            "",
            "Study materials (*.pdf *.pptx *.docx *.png *.jpg *.jpeg *.jpe *.jpef *.webp *.bmp *.gif *.txt *.md);;All files (*)",
        )
        if not file_paths:
            return

        self.operation_status.setText(
            f"Preparing {assessment_type.lower()} guide from {len(file_paths)} file(s)…"
        )
        self._prep_thread = PrepGuideThread(
            file_paths,
            assessment_type,
            self.subject_input.text().strip(),
        )
        self._prep_thread.status.connect(self.operation_status.setText)
        document = self._lecture
        expected = self.notes_area.toPlainText()
        self._prep_thread.finished.connect(lambda guide: self._on_prep_guide_finished(guide, document, expected))
        self._prep_thread.error.connect(self._on_prep_guide_error)
        self._start_job(self._prep_thread)

    def _on_prep_guide_finished(self, guide, document=None, expected=None):
        self._store_generated('notes', guide, document, expected=expected)
        if document is None or document is self._lecture:
            self.operation_status.setText("Exam preparation guide ready.")
            self._switch_tab(0)

    def _on_prep_guide_error(self, err):
        self.operation_status.setText(f"Prep guide failed: {err}")
        QMessageBox.warning(self, "Prep guide failed", err)

    def _on_transcript(self, text: str):
        first = not self._last_transcript
        cursor = self.transcript_area.textCursor()
        cursor.movePosition(cursor.End)
        cursor.insertText(text, QTextCharFormat())
        self.transcript_area.setTextCursor(cursor)
        self._last_transcript = self.transcript_area.toPlainText()
        if first:
            self._refresh_material_actions()

    def _connect_transcription_events(self, worker):
        worker.transcript_segment.connect(self._on_transcript_segment)
        worker.metrics_updated.connect(self._on_transcription_metrics)
        worker.partial_transcript_updated.connect(
            lambda text: self.operation_status.setText(f'Processing · {text[-140:]}') if text else None)
        worker.transcript_ready.connect(self._on_transcription_ready)

    def _on_transcript_segment(self, segment):
        self._transcript_segments.append(segment)

    def _on_transcription_metrics(self, metrics):
        parts = []
        if metrics.get('backend'):
            parts.append(str(metrics['backend']))
        if metrics.get('inference_seconds') and metrics.get('audio_seconds'):
            parts.append(f"processing {metrics['inference_seconds'] / metrics['audio_seconds']:.2f}× real time")
        if metrics.get('backlog_seconds', 0) >= 2:
            parts.append(f"{metrics['backlog_seconds']:.0f}s pending")
        if metrics.get('audio_interruptions'):
            parts.append(f"{metrics['audio_interruptions']} audio interruptions")
        if parts:
            self.operation_status.setText('Processing · ' + ' · '.join(parts))

    def _on_transcription_ready(self):
        self._lecture['complete'] = True
        self._render_transcript()
        self._save_active_lecture()
        self.transcript_tools.display(self._lecture)
        self._switch_tab(1)

    def _save_transcript_archive(self, complete=False):
        if complete:
            self._lecture['complete'] = True
        self._render_transcript()
        self.transcript_tools.display(self._lecture)
        self._save_active_lecture()
        self._refresh_speaker_controls()

    def _render_transcript(self, *, refresh_speakers=True):
        if refresh_speakers:
            self._refresh_speaker_controls()
        self._transcript_ranges = []
        self.transcript_area.clear()
        cursor = self.transcript_area.textCursor()
        passage_format = QTextBlockFormat()
        passage_format.setBottomMargin(10)
        passage_format.setLineHeight(128, QTextBlockFormat.ProportionalHeight)
        pal = current_palette()
        clock_format = QTextCharFormat()
        clock_format.setForeground(QColor(pal['muted']))
        clock_format.setFontPointSize(10)
        clock_format.setFontWeight(QFont.DemiBold)
        speaker_format = QTextCharFormat()
        speaker_format.setForeground(QColor(pal['accent']))
        speaker_format.setFontWeight(QFont.DemiBold)
        speech_format = QTextCharFormat()
        speech_format.setForeground(QColor(pal['text']))
        displays = self._lecture.get('speaker_names', {})
        kind, selected = self.speaker_panel.selection()
        lines = []
        visible_passages = []
        for segment in self._transcript_segments:
            identity = segment.get('speaker', '')
            speaker = displays.get(identity, identity)
            start = segment['start']
            text = segment.get('edited_text', segment['text'])
            speaker_prefix = f'{speaker} · ' if speaker else ''
            lines.append(f'[{timestamp(start)}] {speaker_prefix}{text}')
            if (kind == 'speaker' and identity != selected or kind == 'uncertain' and identity
                    or kind == 'overlap' and segment['id'] not in self._overlap_rows):
                continue
            if cursor.position():
                cursor.insertBlock(passage_format, speech_format)
            else:
                cursor.setBlockFormat(passage_format)
            begin = cursor.position()
            clock_format.setToolTip(f'Play from {timestamp(start)}')
            cursor.insertText(playback_time(start) + '   ', clock_format)
            cursor.insertText(speaker_prefix, speaker_format)
            text_start = cursor.position()
            visible_text = text.replace('\r\n', '\n').replace('\r', '\n')
            cursor.insertText(visible_text, speech_format)
            self._transcript_ranges.append((begin, cursor.position(), segment))
            visible_passages.append((begin, cursor.position(), start, segment['end'], text_start, visible_text))
        if kind == 'all':
            placeholder = 'Open Notes to start a recording, or choose Import audio.'
        else:
            placeholder = 'No passages match this filter.'
        self.transcript_area.setPlaceholderText(placeholder)
        cursor.setPosition(0)
        self.transcript_area.setTextCursor(cursor)
        self._last_transcript = '\n'.join(lines)
        self.transcript_navigation.set_passages(visible_passages)
        self._sync_split_transcript()
        self._refresh_material_actions()

    def _filter_transcript(self):
        self._render_transcript(refresh_speakers=False)

    def _open_transcript_search(self):
        if self.transcript_tools.find.isEnabled():
            self.transcript_navigation.open_search()

    def _show_transcript_bookmarks(self):
        document = self._lecture
        saved = document.get('bookmarks', [])
        selection = self._selected_passages()
        passage = selection[0]['start'] if len(selection) == 1 else None
        dialog = TranscriptBookmarks(saved, self.transcript_tools.current_time(), passage, self)
        apply_theme(dialog)
        if dialog.exec_() != QDialog.Accepted or document is not self._lecture:
            return
        if dialog.bookmarks != saved:
            document['bookmarks'] = dialog.bookmarks
            if not self._save_active_lecture():
                document['bookmarks'] = saved
                return
        if dialog.jump_time is not None:
            self._seek_transcript(dialog.jump_time)
            self.transcript_tools.jump_to(dialog.jump_time)

    def _play_speaker_sample(self, identity):
        from annie.diarization import speaker_voice_sample
        sample = speaker_voice_sample(self._transcript_segments, identity, self._overlap_windows)
        if sample:
            self._seek_transcript(sample[0])
            self.transcript_tools.play_at(*sample)
        else:
            self.transcript_tools.set_status('No clean voice sample is available for this speaker.')

    def _selected_passages(self):
        cursor = self.transcript_area.textCursor()
        if cursor.hasSelection():
            return [row for start, end, row in self._transcript_ranges
                    if start < cursor.selectionEnd() and end > cursor.selectionStart()]
        return [row for start, end, row in self._transcript_ranges if start <= cursor.position() <= end]

    def _edit_current_passage(self):
        if self._transcribing():
            return
        rows = self._selected_passages()
        if len(rows) == 1:
            self._edit_passage(rows[0])
        elif rows:
            self.transcript_tools.set_status('Select one passage to edit its text.')

    def _assign_transcript_selection(self):
        if self._transcribing():
            return
        rows = self._selected_passages()
        if rows:
            self._assign_passages(rows)

    def eventFilter(self, watched, event):
        if (watched is getattr(self, 'prayer_mini_card', None)
                and event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton):
            from annie.prayer_startup import launch as launch_prayer_widget
            launch_prayer_widget()
            return True
        if (watched is getattr(self, '_transcript_viewport', None)
                and event.type() in (QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick) and event.button() == Qt.LeftButton):
            point = self.transcript_area.cursorForPosition(event.pos()).position()
            double = event.type() == QEvent.MouseButtonDblClick
            segment = next((row for left, right, row in self._transcript_ranges
                            if left <= point <= (right if double else left + len(playback_time(row['start'])))), None)
            if segment:
                self._seek_transcript(segment['start'], play=True)
                return True
        return super().eventFilter(watched, event)

    def _transcript_menu(self, point):
        cursor = self.transcript_area.cursorForPosition(point)
        current = next((row for start, end, row in self._transcript_ranges if start <= cursor.position() <= end), None)
        menu = self.transcript_area.createStandardContextMenu()
        busy = self.worker and (self.worker.isRunning() or self.worker in self._jobs)
        if current and not busy:
            selected = self.transcript_area.textCursor()
            rows = [row for start, end, row in self._transcript_ranges
                    if selected.hasSelection() and start < selected.selectionEnd() and end > selected.selectionStart()]
            menu.addSeparator()
            menu.addAction('Play this passage', lambda: self._seek_transcript(current['start'], play=True))
            menu.addAction('Edit passage text…', lambda: self._edit_passage(current))
            menu.addAction('Assign selected passage(s)…', lambda: self._assign_passages(rows or [current]))
            if current.get('speaker'):
                menu.addAction('Rename all passages by this speaker…', lambda: self._rename_speaker(current['speaker']))
                menu.addAction('Merge this speaker into another…', lambda: self._merge_speaker(current['speaker']))
        menu.exec_(self.transcript_area.viewport().mapToGlobal(point))

    def _track_transcript_revision(self):
        self._add_lecture_revision({'segments': deepcopy(self._transcript_segments),
                                    'speaker_names': dict(self._lecture.get('speaker_names', {}))})

    def _finish_transcript_edit(self):
        self._lecture['speaker_reviewed'] = True
        self._render_transcript()
        self._save_active_lecture()

    def _edit_passage(self, current):
        text, ok = QInputDialog.getMultiLineText(self, 'Edit passage', 'Transcript text',
                                               current.get('edited_text', current['text']))
        if ok and text.strip():
            self._track_transcript_revision()
            current['edited_text'] = text.strip()
            self._render_transcript()
            self._save_active_lecture()
            self.review_page.status.setText('A local transcript edit was saved. Source quotes still refer to the original recording. Recheck any finding affected by the edit.')

    def _speaker_options(self):
        names = self._lecture.get('speaker_names', {})
        return {f'{names.get(identity, identity)} [{identity}]': identity for identity in
                sorted({row.get('speaker') for row in self._transcript_segments if row.get('speaker')})}

    def _assign_passages(self, rows):
        options = self._speaker_options()
        new = 'Create a speaker…'
        clear = 'Leave unassigned'
        available = [*options, new, clear] if options else [new, clear]
        choice, ok = QInputDialog.getItem(self, 'Assign speaker', 'Speaker', available, 0, False)
        if not ok:
            return
        name = ''
        if choice == new:
            name = self.transcript_tools.choose_label(f'Speaker {len(options)+1}')
            if not name:
                return
            identity = f'manual-{uuid.uuid4().hex[:8]}'
        else:
            identity = options.get(choice, '')
        if all(row.get('speaker', '') == identity for row in rows):
            return
        self._track_transcript_revision()
        if name:
            self._lecture.setdefault('speaker_names', {})[identity] = name
        for row in rows:
            row['speaker'] = identity
        self._finish_transcript_edit()

    def _rename_speaker(self, identity):
        names = self._lecture.setdefault('speaker_names', {})
        name = self.transcript_tools.choose_label(names.get(identity, identity))
        if name:
            self._track_transcript_revision()
            names[identity] = name
            self._finish_transcript_edit()

    def _merge_speaker(self, source):
        options = {key: value for key, value in self._speaker_options().items() if value != source}
        if not options:
            self.transcript_tools.set_status('There is no other speaker to merge into.')
            return
        choice, ok = QInputDialog.getItem(self, 'Merge speaker', 'Merge all passages into', list(options), 0, False)
        if ok:
            self._track_transcript_revision()
            for row in self._transcript_segments:
                if row.get('speaker') == source:
                    row['speaker'] = options[choice]
            self._lecture.get('speaker_names', {}).pop(source, None)
            self._finish_transcript_edit()

    def _refresh_speaker_controls(self):
        from annie.diarization import diarization_ready, overlap_windows, overlapping_passages
        tools = self.transcript_tools
        running = self._speaker_job is not None
        audio = self._lecture.get('audio_path')
        has_audio = bool(audio and Path(audio).is_file())
        editable = not self._transcribing()
        tools.find.setEnabled(editable and bool(self._transcript_segments))
        tools.bookmarks.setEnabled(editable and bool(self._transcript_segments or self._lecture.get('bookmarks')
                                                     or tools.play.isEnabled()))
        tools.diarize.setEnabled(not running and editable and bool(self._transcript_segments) and has_audio)
        tools.diarize.setText('Label speakers…' if diarization_ready(self._diarization_model) else 'Set up speakers…')
        tools.cancel.setVisible(running)
        self._overlap_windows = overlap_windows(self._lecture.get('speaker_turns'))
        self._overlap_rows = overlapping_passages(self._transcript_segments, self._overlap_windows)
        counts = Counter(row.get('speaker') or '' for row in self._transcript_segments)
        uncertain = counts.pop('', 0)
        self.speaker_panel.display(counts, self._lecture.get('speaker_names', {}),
            len(self._transcript_segments), uncertain, len(self._overlap_rows), has_audio=tools.play.isEnabled(),
            editable=editable)

    @staticmethod
    def _load_speaker_model():
        try:
            return (DATA_DIR / 'speaker-model-folder.txt').read_text(encoding='utf-8').strip() or None
        except (OSError, UnicodeError):
            return None

    def _request_diarization(self):
        from annie.diarization import diarization_ready
        if self._speaker_job:
            return
        if not diarization_ready(self._diarization_model):
            self._open_audio_setup(models=True)
            return
        if self._lecture.get('speaker_reviewed'):
            accepted = QMessageBox.question(self, 'Run speaker detection again?',
                'Save the current labels to lecture history and replace them with a new automatic pass?',
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if accepted != QMessageBox.Yes:
                return
        count, ok = QInputDialog.getInt(self, 'Speakers', 'Expected speakers (0 to detect automatically)', 0, 0, 40)
        if ok:
            self._start_diarization(count or None)

    def _start_diarization_if_ready(self):
        if self._speaker_job or not self._transcript_segments or self._lecture.get('speaker_reviewed'):
            return
        from annie.diarization import diarization_ready
        if self._lecture.get('audio_path') and diarization_ready(self._diarization_model):
            self._start_diarization()

    def _start_diarization(self, count=None):
        audio = self._lecture.get('audio_path')
        if self._speaker_job or not audio or not Path(audio).is_file() or not self._transcript_segments:
            return
        document = self._lecture
        job = SpeakerDetection(audio, self._diarization_model, count, self)
        self._speaker_job = job
        signature = self._speaker_signature(document)
        job.result.connect(lambda turns: self._finish_diarization_result(document, signature, job, turns))
        job.error.connect(lambda error: self.transcript_tools.set_status(error)
                          if document is self._lecture else None)
        job.finished.connect(self._diarization_finished)
        self.transcript_tools.set_status('Identifying speakers on this computer…')
        self._refresh_speaker_controls()
        self._start_job(job)

    @staticmethod
    def _speaker_signature(document):
        return (document.get('audio_path'), dict(document.get('speaker_names', {})),
                tuple((row.get('id'), row['start'], row['end'], row.get('speaker'), row.get('edited_text'))
                      for row in document['segments']))

    def _finish_diarization_result(self, document, signature, job, turns):
        if job.cancel_event.is_set():
            return
        if self._speaker_signature(document) != signature:
            if document is self._lecture:
                self.transcript_tools.set_status('The audio or speaker labels changed. Run speaker analysis again to apply a new result.')
            return
        self._apply_diarization(document, turns)

    def _apply_diarization(self, document, turns):
        if not turns:
            self.transcript_tools.set_status('No speaker intervals were detected. The existing transcript is available.')
            return
        from annie.diarization import assign_speaker_words, assign_speakers
        from annie.lecture_archive import archive_segments
        originals = archive_segments(document.get('source_segments', document['segments']))
        document['source_segments'] = originals
        rows = archive_segments(document['segments'])
        assignments = assign_speakers(originals, turns)
        timed_words = assign_speaker_words(originals, turns)
        history = document.setdefault('revisions', [])
        history.append({'saved_at': datetime.datetime.now().isoformat(timespec='seconds'),
                        'segments': rows, 'speaker_names': dict(document.get('speaker_names', {}))})
        del history[:-25]
        by_original = {}
        for row in rows:
            by_original.setdefault(row.get('source_segment_id', row['id']), []).append(row)
        passages = []
        for original in originals:
            identity = original['id']
            previous = by_original.get(identity, [original])
            if any('edited_text' in row for row in previous):
                current = assign_speakers(previous, turns)
                passages.extend({**row, 'speaker': current.get(row['id'], '')} for row in previous)
                continue
            words = timed_words.get(identity, [])
            speakers = {word['speaker'] for word in words if word['speaker']}
            if len(speakers) <= 1 or ' '.join(''.join(word['text'] for word in words).split()) != ' '.join(original['text'].split()):
                passages.append({**original, 'speaker': assignments.get(identity, '')})
                continue
            from itertools import groupby
            for index, (speaker, group) in enumerate(groupby(words, key=lambda word: word['speaker'])):
                items = list(group)
                passages.append({**original, 'id': f'{identity}-{index}', 'source_segment_id': identity,
                    'speaker': speaker, 'start': items[0]['start'], 'end': items[-1]['end'],
                    'text': ''.join(word['text'] for word in items).strip(), 'words': items})
        document['segments'][:] = passages
        document['speaker_names'] = {}
        document['speaker_turns'] = turns
        document['speaker_reviewed'] = False
        if document is self._lecture:
            self._render_transcript()
            self._save_active_lecture()
            self.transcript_tools.set_status('Speaker labels are ready. Choose a speaker or a review filter.')
        else:
            self._persist_lecture(document)

    def _cancel_diarization(self):
        if self._speaker_job:
            self._speaker_job.cancel_event.set()

    def _diarization_finished(self):
        self._speaker_job = None
        self._refresh_speaker_controls()

    def _seek_transcript(self, seconds, *, play=False):
        if self.stack.currentIndex() != 1:
            self._switch_tab(1)
        exact = next((r for r in self._transcript_ranges if r[2]['start'] == seconds), None)
        match = exact or next((r for r in self._transcript_ranges
                               if r[2]['start'] <= seconds < r[2]['end']), None)
        if match is None:
            original = next((row for row in self._lecture.get('source_segments', ())
                             if row['start'] <= seconds < row['end']), None)
            if original:
                pieces = (row for row in self._transcript_ranges if row[2].get('source_segment_id') == original['id'])
                match = min(pieces, key=lambda row: abs(row[2]['start'] - seconds), default=None)
        if match is None and self.speaker_panel.selection()[0] != 'all':
            self.speaker_panel.filters.setCurrentIndex(0)
            self._seek_transcript(seconds, play=play)
            return
        if match is not None:
            cursor = self.transcript_area.textCursor()
            cursor.setPosition(match[0])
            cursor.setPosition(match[1], QTextCursor.KeepAnchor)
            self.transcript_area.setTextCursor(cursor)
            self.transcript_area.ensureCursorVisible()
        if play:
            self.transcript_tools.play_at(seconds)

    def _show_transcript_evidence(self, seconds):
        action = self.review_page._current()
        self._open_evidence_source(action.get('source_name') if action else None, seconds)

    def _open_evidence_source(self, source, seconds):
        if source and source != self._lecture_source_name:
            if self.worker and (self.worker.isRunning() or self.worker in self._jobs):
                self.operation_status.setText('Finish transcription before opening the evidence lecture.')
                return
            match = next((path for path, document in library_entries(DATA_DIR)
                          if document['source_name'] == source), None)
            if not match or not self._open_lecture_path(match):
                self.operation_status.setText('This finding has a saved quote. Its lecture archive is unavailable.')
                return
        self._seek_transcript(seconds, play=True)

    def _on_summary(self, summary_text: str):
        if summary_text.startswith(('# Recording Error', '# Incomplete Recording', '# Transcription Error',
                                    '# Empty Recording', '# Empty Meeting', '# Notes Error')):
            self.operation_status.setText(summary_text.splitlines()[0].lstrip('# '))
            return
        self._store_generated('notes', summary_text, expected='')
        self._switch_tab(0)

    def _refresh_due_cards(self):
        import sqlite3
        from annie.flashcard_review import CardReviews
        try:
            count = sum(1 for _ in CardReviews(DATA_DIR).due())
        except (OSError, ValueError, sqlite3.Error):
            self.due_cards.hide()
            return
        self.due_cards.setText(f'Review flashcards · {count} due')
        self.due_cards.setVisible(bool(count))

    def _on_flashcards_or_hub_changed(self):
        self._refresh_due_cards()
        if hasattr(self, 'flashcards_page'):
            self.flashcards_page.reload()
        if hasattr(self, 'student_hub_page'):
            self.student_hub_page.reload()
        if hasattr(self, 'home_page'):
            self.home_page.refresh_summary(DATA_DIR)

    def _open_course_cram(self, course):
        self._switch_tab(FLASHCARDS_PAGE)
        self.flashcards_page.start_course_cram(course)

    def _drill_weak_flashcards(self):
        self._switch_tab(FLASHCARDS_PAGE)
        self.flashcards_page.start_study(deck_id=None, mode='weak', study_mode='flip')

    def _open_add_mistake(self):
        self._switch_tab(STUDENT_HUB_PAGE)
        self.student_hub_page.open_add_mistake_dialog()

    def _start_course_focus(self, course):
        self._switch_tab(5)
        try:
            subject = self.study_page.store.add_subject(course)
            self.study_page._load_subjects(subject['id'])
        except ValueError:
            pass

    def _create_card_from_note_selection(self):
        sel = self.notes_area.textCursor().selectedText().replace('\u2029', '\n').strip()
        if not sel:
            sel = self.user_scratchpad.textCursor().selectedText().replace('\u2029', '\n').strip()
        self._switch_tab(FLASHCARDS_PAGE)
        self.flashcards_page.open_new_card_dialog(front=sel)

    def _review_flashcards(self):
        if self._save_active_lecture():
            self._switch_tab(FLASHCARDS_PAGE)
            self.flashcards_page.reload()
            if sum(1 for _ in self.flashcards_page.store.due()) > 0:
                self.flashcards_page.start_study(deck_id=None, mode='due', study_mode='flip')
            self._refresh_due_cards()

    def _add_flashcard(self):
        from annie.flashcard_review import export_tsv, parse_cards
        front, ok = QInputDialog.getText(self, 'Add flashcard', 'Question')
        if not ok or not front.strip():
            return
        back, ok = QInputDialog.getMultiLineText(self, 'Add flashcard', 'Answer')
        if ok and back.strip():
            rows = parse_cards(self.flashcards_area.toPlainText())
            self.flashcards_area.setPlainText(export_tsv([*rows, (front.strip(), back.strip(), '')]))

    def _export_flashcards(self):
        from annie.flashcard_review import export_tsv, parse_cards
        rows = parse_cards(self.flashcards_area.toPlainText())
        if not rows:
            self.operation_status.setText('Add a flashcard with a question and answer before exporting.')
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Export Anki TSV', 'flashcards.tsv', 'TSV (*.tsv)')
        if path:
            from annie.secure_storage import atomic_write
            try:
                atomic_write(path, export_tsv(rows).encode('utf-8'))
            except OSError as exc:
                self.operation_status.setText(f'Could not export flashcards: {exc}')

    def _generate_anki(self):
        text = self.notes_area.toPlainText() or self._last_transcript
        if not text:
            QMessageBox.information(self, "No Content", "Record or import a lecture first.")
            return

        self.gen_anki_btn.setEnabled(False)
        self.gen_anki_btn.setText("Generating...")

        user_notes = self.user_scratchpad.toPlainText().strip()
        self._anki_thread = AnkiGenThread(text, self.subject_input.text().strip(), user_notes=user_notes)
        document = self._lecture
        expected = self.flashcards_area.toPlainText()
        self._anki_thread.finished.connect(lambda deck: self._on_anki_finished(deck, document, expected))
        self._anki_thread.error.connect(self._on_anki_error)
        self._start_job(self._anki_thread)

    def _on_anki_finished(self, deck, document=None, expected=None):
        self.gen_anki_btn.setText("Make flashcards")
        from annie.flashcard_review import export_tsv, parse_cards
        rows = parse_cards(deck)
        if not rows:
            self.operation_status.setText('Generated cards did not contain a valid TSV deck.')
            return
        self._store_generated('cards', export_tsv(rows), document, expected=expected)
        if document is None or document is self._lecture:
            self._switch_tab(2)

    def _on_anki_error(self, err):
        self.gen_anki_btn.setText("Make flashcards")
        self.operation_status.setText(f"Flashcards could not be generated: {err}")

    def _render_chat(self):
        session = self._lecture.get('chat', [])
        self.chat_history.setPlainText('\n\n'.join(
            ('You' if row['role'] == 'user' else 'Annie') + ': ' + row['text']
            for row in session))
        self.chat_history.moveCursor(QTextCursor.End)
        self.use_chat_source.setText('Attach this lecture to the conversation' if not self._lecture.get('chat_context')
                                     else 'Update attached lecture material')

    def _new_chat(self):
        if self._lecture.get('chat'):
            self._lecture.setdefault('past_chats', []).append(
                {'chat': self._lecture.pop('chat'), 'context': self._lecture.get('chat_context', '')})
            self._lecture.pop('chat_context', None)
            self._render_chat()
            self._save_active_lecture()

    def _restore_chat(self):
        sessions = self._lecture.get('past_chats', [])
        if not sessions:
            self.operation_status.setText('There are no previous conversations for this lecture.')
            return
        choices = [f"{i+1}. {item['chat'][0]['text'][:60]}" for i, item in enumerate(sessions)]
        choice, accepted = QInputDialog.getItem(self, 'Conversations', 'Conversation', choices, 0, False)
        if accepted:
            saved = sessions.pop(choices.index(choice))
            self._new_chat()
            self._lecture.update(chat=saved['chat'], chat_context=saved['context'])
            self._render_chat()
            self._save_active_lecture()

    def _send_chat(self):
        question = self.chat_input.text().strip()
        if not question or any(isinstance(job, StudyChatThread) and job.isRunning() for job in self._jobs):
            return
        document = self._lecture
        session = document.setdefault('chat', [])
        session.append({'role': 'user', 'text': question})
        self.chat_input.clear()
        self._render_chat()
        context = ''
        if self.use_chat_source.isChecked():
            self.use_chat_source.setChecked(False)
            context = (self.notes_area.toPlainText() or self._last_transcript)[:30000]
            if context:
                document['chat_context'] = context
                self._render_chat()
                self.operation_status.setText('Sending the selected lecture material and dialog to Gemini…')
        if document.get('chat_context'):
            context = 'Selected lecture material, use as reference only:\n' + document['chat_context'] + '\n\n'
        history = '\n'.join(f"{row['role']}: {row['text']}" for row in session[-20:])
        self._save_active_lecture()
        thread = StudyChatThread(context + history[-24000:])
        thread.finished.connect(lambda reply: self._on_chat_finished(reply, document, session))
        thread.error.connect(lambda err: self.operation_status.setText(f'Assistant: {err}'))
        self._start_job(thread)

    def _on_chat_finished(self, reply, document=None, session=None):
        document = self._lecture if document is None else document
        session = document.setdefault('chat', []) if session is None else session
        session.append({'role': 'assistant', 'text': reply})
        if document is self._lecture:
            self._render_chat()
            self._save_active_lecture()
        else:
            self._persist_lecture(document)

    def _show_export_menu(self):
        menu = QMenu(self)
        notes_commands = (('Copy notes', self._copy_notes), ('Obsidian Markdown (.md)', self._save_obsidian),
                          ('Notes as HTML (.html)', self._export_pdf))
        transcript_commands = (('Transcript text (.txt)', self._save_txt), ('Timed captions (.vtt)', self._export_captions))
        sections = [
            ('Notes', notes_commands, bool(self.notes_area.toPlainText().strip())),
            ('Transcript', transcript_commands, bool(self._last_transcript)),
        ]
        in_transcript = self.stack.currentIndex() == 1
        if in_transcript:
            sections.reverse()
        for section, commands, enabled in sections:
            menu.addSection(section)
            for title, callback in commands:
                action = menu.addAction(title, callback)
                action.setEnabled(enabled and (callback != self._export_captions or bool(self._transcript_segments)))

        anchor = self.transcript_tools.export if in_transcript else self.export_btn
        menu.exec_(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def _copy_notes(self):
        text = self.notes_area.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            if self.stack.currentIndex() == 1:
                self.operation_status.setText('Notes copied to clipboard.')
            else:
                self.export_btn.setText("Copied!")
                self.export_feedback_timer.start()

    def _restore_export_label(self):
        self.export_btn.setText('Export…')

    def _save_obsidian(self):
        text = self.notes_area.toPlainText()
        if not text:
            return
        date_str = self._lecture.get("lecture_date") or datetime.date.today().isoformat()
        subj = self.subject_input.text().strip() or "Lecture"
        frontmatter = f"---\ntags:\n  - university\n  - lecture\n  - {subj.replace(' ', '_').lower()}\ndate: {date_str}\n---\n\n"
        path, _ = QFileDialog.getSaveFileName(self, "Save Obsidian Note", f"{subj.replace(' ', '_')}_{date_str}.md", "Markdown (*.md)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(frontmatter + text)

    def _export_pdf(self):
        text = self.notes_area.toPlainText()
        if not text:
            return
        date_str = self._lecture.get("lecture_date") or datetime.date.today().isoformat()
        subj = self.subject_input.text().strip() or "Lecture Notes"
        subj, text = escape(subj), escape(text)
        html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{subj}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #1B1E19; color: #F1F3E9; padding: 40px 60px; line-height: 1.6; max-width: 860px; margin: auto; }}
  h1 {{ font-size: 26px; color: #F1F3E9; border-bottom: 2px solid #C5ED87; padding-bottom: 8px; }}
  h3 {{ font-size: 16px; color: #D9FFA5; margin-top: 20px; }}
</style></head>
<body><h1>{subj} ({date_str})</h1><pre style="font-family:inherit; white-space:pre-wrap;">{text}</pre></body></html>"""
        path, _ = QFileDialog.getSaveFileName(self, "Export notes as HTML", f"{subj.replace(' ', '_')}_{date_str}.html", "HTML (*.html)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            webbrowser.open(path)

    def _save_txt(self):
        text = self._last_transcript
        if text:
            path, _ = QFileDialog.getSaveFileName(self, "Save Transcript", "transcript.txt", "Text (*.txt)")
            if path:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)

    def _export_captions(self):
        if not self._transcript_segments:
            return
        from annie.secure_storage import atomic_write
        path, _ = QFileDialog.getSaveFileName(self, 'Export timed captions', 'transcript.vtt', 'WebVTT (*.vtt)')
        if not path:
            return
        labels = self._lecture.get('speaker_names', {})
        rows = ['WEBVTT', '']
        for segment in self._transcript_segments:
            rows.append(f"{timestamp(segment['start'])} --> {timestamp(segment['end'])}")
            text = escape(segment.get('edited_text', segment['text']))
            speaker = segment.get('speaker')
            rows.extend([(f"<v {escape(labels.get(speaker, speaker))}>{text}</v>" if speaker else text), ''])
        try:
            atomic_write(path, '\n'.join(rows).encode('utf-8'))
        except OSError as exc:
            self.operation_status.setText(f'Could not export captions: {exc}')

    def is_active(self) -> bool:
        return self._recording

    def _on_worker_status(self, status):
        self.operation_status.setText(status)

    def _set_capture_status(self, state):
        self.capture_status.setText(f'Audio input · {state}' if state else '')
        self.capture_status.setVisible(bool(state))

    def _refresh_audio_controls(self):
        transcribing = self._transcribing()
        preparing = bool(self._audio_setup and self._audio_setup.task)
        ready = not (transcribing or preparing)
        self.recording_panel.setVisible(self.stack.currentIndex() == 0 and not self._recording_session)
        if hasattr(self, 'recording_pill'):
            self.recording_pill.setVisible(self._recording_session)
        self.signal_widget.setVisible(self._recording)
        self.stop_recording_btn.setVisible(self._recording_session)
        self.stop_recording_btn.setEnabled(self._recording)
        self.stop_recording_btn.setText('Stop recording' if self._recording else 'Finishing…')
        if self._recording and not self._rec_clock_timer.isActive():
            self._rec_clock_timer.start()
        elif not self._recording:
            self._rec_clock_timer.stop()
            if hasattr(self, 'recording_clock'):
                self.recording_clock.setText('00:00:00')
        if hasattr(self, 'top_record_btn'):
            self.top_record_btn.setVisible((self.width() >= 900) and (not self._recording_session))
        self.audio_check.setEnabled(ready)
        self.import_audio_button.setEnabled(ready)
        self.library_button.setEnabled(not transcribing)
        self.home_page.record.setEnabled(ready)
        self.home_page.import_audio.setEnabled(ready)
        self.home_page.library.setEnabled(not transcribing)
        self.record_btn.setEnabled(ready)
        self.record_btn.setText('Processing audio…' if transcribing else 'Start recording')
        state = 'busy' if transcribing else 'idle'
        if self.record_btn.property('state') != state:
            self._set_record_button_state(state)

    def _refresh_material_actions(self):
        transcript = bool(self._last_transcript.strip())
        highlights = bool(self.user_scratchpad.toPlainText().strip())
        notes = bool(self.notes_area.toPlainText().strip())
        self.fuse_btn.setEnabled((transcript or highlights) and getattr(self, '_fusion_thread', None) not in self._jobs)
        cards_ready = (transcript or notes) and getattr(self, '_anki_thread', None) not in self._jobs
        self.gen_anki_btn.setEnabled(cards_ready)
        if hasattr(self, 'notes_make_cards_btn'):
            self.notes_make_cards_btn.setEnabled(cards_ready)
        self.export_btn.setEnabled(transcript or notes)
        self.transcript_tools.export.setEnabled(transcript or notes)

    def _on_capture_started(self):
        if self._recording:
            self._capture_clock = monotonic()
            self._set_capture_status('Recording')
            self.signal_widget.set_active(True)

    def _on_capture_finished(self):
        self._capture_clock = None
        if self._recording:
            self._recording = False
            self.meeting_state_changed.emit(False)
        self.signal_widget.set_active(False)
        self._set_capture_status('Stopped')
        self._refresh_audio_controls()

    def _on_backlog(self, seconds):
        if seconds >= 2:
            self.operation_status.setText(f"Processing · {seconds:.0f}s of audio pending")

    def _on_recording_saved(self, path):
        self._last_recording_path = path
        self._lecture['audio_path'] = path
        self.operation_status.setToolTip(f"Audio recording: {path}")
        self._save_active_lecture()

    def _start_job(self, job):
        # Retain all QThreads, including jobs whose custom 'finished' signal
        # fires before QThread.run() has actually returned.
        self._jobs.add(job)
        job.start()
        self._job_timer.start(100)

    def _reap_jobs(self):
        finished = False
        for job in list(self._jobs):
            if job.isFinished():
                finished = True
                self._jobs.discard(job)
                if job is self.worker:
                    self._capture_clock = None
                    self._save_transcript_archive()
                    self._start_diarization_if_ready()
                    self._recording_session = False
                    self.signal_widget.set_active(False)
                    self._set_capture_status('')
                    if self._recording:
                        self._recording = False
                        self.meeting_state_changed.emit(False)
                    self._refresh_audio_controls()
        if finished:
            self._refresh_material_actions()
        if not self._jobs:
            self._job_timer.stop()

    def has_running_jobs(self):
        return (any(job.isRunning() for job in self._jobs) or
                (self._audio_setup is not None and self._audio_setup.task is not None) or
                self.updates_panel.service.is_running() or
                self.updates_panel.downloads.is_running() or
                self.timetable_view.has_running_job() or self.study_page.has_running_job() or
                self.planner_page.has_running_job() or self.review_page.has_running_job()
                or self.lab_page.has_running_job())

    def stop_jobs(self):
        self._activity.pause()
        self._capture_clock = None
        if self._audio_setup is not None:
            self._audio_setup.reject()
        self.updates_panel.service.stop()
        self.updates_panel.downloads.cancel()
        if self.updates_panel.dialog is not None:
            self.updates_panel.dialog.close()
        self.study_page.stop_background()
        self.planner_page.stop_background()
        self.review_page.stop_background()
        self.lab_page.stop_background()
        self.timetable_view.stop_background()
        self._prayer_mini_timer.stop()
        self._prayer_init_timer.stop()
        if hasattr(self, '_rec_clock_timer'):
            self._rec_clock_timer.stop()
        self._cancel_diarization()
        if self._mini_dock is not None:
            self._mini_dock.hide_immediately()
        if self._preview_splash is not None:
            self._preview_splash.hide()
        if self._preview_prayer_popup is not None:
            self._preview_prayer_popup.hide_immediately()
        if self._preview_event_prompt is not None:
            self._preview_event_prompt.hide_immediately()
        for job in list(self._jobs):
            if job.isRunning():
                if hasattr(job, 'stop'):
                    job.stop()
                else:
                    job.requestInterruption()
        self._recording = False
        self.signal_widget.set_active(False)
        self.meeting_state_changed.emit(False)

    def closeEvent(self, event):
        if not self._save_active_lecture():
            event.ignore()
            return
        self.radar_page.stop_receiver()
        if self._annotation_dialog is not None:
            self._annotation_dialog.close()
        self.stop_jobs()
        if sys.platform == 'darwin' and not self.testAttribute(Qt.WA_DontShowOnScreen):
            from annie.macos_support import set_accessory_mode
            set_accessory_mode()
        # Keep worker references alive while an in-flight model request ends.
        # The cached window can be reopened after closing its visible surface.
        super().closeEvent(event)
