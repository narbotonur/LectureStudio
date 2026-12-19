"""Week calendar: a single painted time grid, cached data and background loading."""
import datetime as dt
from pathlib import Path
import sqlite3
import time
import zlib
from dataclasses import dataclass

from PyQt5.QtCore import QDateTime, Qt, QRectF, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (QAbstractScrollArea, QComboBox, QDateTimeEdit, QDialog, QFormLayout,
                            QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                            QMessageBox, QProgressBar, QPushButton, QToolTip, QVBoxLayout, QWidget)
from annie.gui.design import UI_FONT, apply_theme, current_palette, label, role
from annie.planner import LocalCalendarStore, _event_interval

TZ = dt.timezone(dt.timedelta(hours=5))
COLORS = ('#6366F1', '#8B5CF6', '#10B981', '#F59E0B', '#EC4899', '#06B6D4')
_RETIRED_WORKERS = set()


@dataclass
class CalendarBlock:
    event: dict
    day: int
    start: float
    end: float
    all_day: bool = False
    lane: int = 0
    lanes: int = 1


def build_blocks(events, monday):
    """Clip events to each local day and allocate lanes for overlapping times."""
    blocks = []
    for event in events:
        if event.get('status') == 'cancelled':
            continue
        try:
            start_data, end_data = event.get('start', {}), event.get('end', {})
            all_day = 'dateTime' not in start_data
            if all_day:
                start = dt.datetime.combine(dt.date.fromisoformat(start_data['date']), dt.time(), TZ)
                end = dt.datetime.combine(dt.date.fromisoformat(end_data.get('date', '')), dt.time(), TZ)
            else:
                start = dt.datetime.fromisoformat(start_data['dateTime'].replace('Z', '+00:00'))
                end = dt.datetime.fromisoformat(end_data['dateTime'].replace('Z', '+00:00'))
                start = start.replace(tzinfo=TZ) if start.tzinfo is None else start.astimezone(TZ)
                end = end.replace(tzinfo=TZ) if end.tzinfo is None else end.astimezone(TZ)
            if end <= start:
                continue
            for day in range(7):
                midnight = dt.datetime.combine(monday + dt.timedelta(days=day), dt.time(), TZ)
                tomorrow = midnight + dt.timedelta(days=1)
                if start < tomorrow and end > midnight:
                    a = max(0, (start - midnight).total_seconds() / 60)
                    b = min(1440, (end - midnight).total_seconds() / 60)
                    blocks.append(CalendarBlock(event, day, a, b, all_day))
        except (ValueError, KeyError, TypeError):
            continue

    for day in range(7):
        timed = sorted((b for b in blocks if b.day == day and not b.all_day), key=lambda b: (b.start, b.end))
        group, ends = [], []

        def finalize():
            for item in group:
                item.lanes = len(ends)

        for block in timed:
            if group and block.start >= max(ends):
                finalize()
                group, ends = [], []
            lane = next((i for i, end in enumerate(ends) if end <= block.start), len(ends))
            if lane == len(ends):
                ends.append(block.end)
            else:
                ends[lane] = block.end
            block.lane = lane
            group.append(block)
        finalize()
    return blocks


class WeekGrid(QAbstractScrollArea):
    selected = pyqtSignal(str)
    HOUR = 48
    GUTTER = 54

    def __init__(self, parent=None):
        super().__init__(parent)
        self.monday = dt.datetime.now(TZ).date()
        self.monday -= dt.timedelta(days=self.monday.weekday())
        self.blocks = []
        self.prayer_blocks = []
        self.deadline_blocks = []
        self._hits = []
        self._all_day_rows = 0
        self.setFrameShape(self.NoFrame)
        self.setAccessibleName('Weekly calendar, seven days with hourly time grid')
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        # Give native wheel scrolling a useful step instead of the default 1 px.
        self.verticalScrollBar().setSingleStep(24)
        self.verticalScrollBar().valueChanged.connect(self.viewport().update)
        self.horizontalScrollBar().valueChanged.connect(self.viewport().update)
        self._clock = QTimer(self)
        self._clock.setInterval(60000)
        self._clock.timeout.connect(self.viewport().update)

    def set_overlays(self, prayer_blocks=(), deadline_blocks=()):
        self.prayer_blocks = list(prayer_blocks)
        self.deadline_blocks = list(deadline_blocks)
        self.viewport().update()

    def set_events(self, events, monday):
        self.monday = monday
        self.blocks = build_blocks(events, monday)
        self._all_day_rows = max((sum(b.all_day and b.day == day for b in self.blocks) for day in range(7)), default=0)
        self._ranges()
        self.viewport().update()

    def _header_height(self):
        return 62 + self._all_day_rows * 24

    def _ranges(self):
        self.day_width = max(86, (self.viewport().width() - self.GUTTER) / 7)
        self.horizontalScrollBar().setRange(0, max(0, int(self.GUTTER + 7 * self.day_width - self.viewport().width())))
        self.verticalScrollBar().setRange(0, max(0, int(24 * self.HOUR - self.viewport().height() + self._header_height())))
        self.verticalScrollBar().setPageStep(max(1, self.viewport().height() - self._header_height()))
        self.horizontalScrollBar().setPageStep(self.viewport().width())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._ranges()

    def wheelEvent(self, event):
        # Trackpads provide pixel deltas including momentum. Preserve them;
        # treating these as mouse-wheel ticks makes Mac scrolling jumpy/slow.
        pixels = event.pixelDelta()
        if not pixels.isNull():
            vertical, horizontal = self.verticalScrollBar(), self.horizontalScrollBar()
            vertical.setValue(vertical.value() - pixels.y())
            horizontal.setValue(horizontal.value() - pixels.x())
            event.accept()
            return
        super().wheelEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._clock.start()

    def hideEvent(self, event):
        self._clock.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.viewport().width(), self.viewport().height()
        header = self._header_height()
        offset = self.verticalScrollBar().value()
        sx = self.horizontalScrollBar().value()
        now = dt.datetime.now(TZ)
        pal = current_palette()
        surface_col = QColor(pal['surface'])
        surface_col.setAlpha(220 if pal['light'] else 160)
        p.fillRect(self.viewport().rect(), surface_col)
        grid_line = QColor(pal['border'])
        grid_line.setAlpha(110)
        half_line = QColor(pal['border'])
        half_line.setAlpha(55)
        today_tint = QColor(pal['accent'])
        today_tint.setAlpha(20 if pal['light'] else 16)

        p.setFont(QFont(UI_FONT, 9))
        for day in range(7):
            x = self.GUTTER + day * self.day_width - sx
            if self.monday + dt.timedelta(days=day) == now.date():
                p.fillRect(QRectF(x, header, self.day_width, h - header), today_tint)
            p.setPen(grid_line)
            p.drawLine(int(x), header, int(x), h)
        for hour in range(25):
            y = header + hour * self.HOUR - offset
            if y < header or y > h:
                continue
            p.setPen(grid_line)
            p.drawLine(self.GUTTER, int(y), w, int(y))
            p.setPen(half_line)
            p.drawLine(self.GUTTER, int(y + self.HOUR / 2), w, int(y + self.HOUR / 2))

        self._hits = []
        p.save()
        p.setClipRect(QRectF(self.GUTTER, header, w - self.GUTTER, max(0, h - header)))
        prayer_rects = {d: [] for d in range(7)}
        for block in self.prayer_blocks:
            x = self.GUTTER + block.day * self.day_width - sx + 4
            y = header + block.start / 60 * self.HOUR - offset
            height = max(22, (block.end - block.start) / 60 * self.HOUR - 2)
            rect = QRectF(x, y, self.day_width - 8, height)
            if 0 <= block.day < 7:
                prayer_rects[block.day].append(rect)
            if rect.bottom() >= header and rect.top() <= h:
                self._draw_block(p, rect, block, kind='prayer', interactive=False)
        for block in self.deadline_blocks:
            x = self.GUTTER + block.day * self.day_width - sx + 4
            y = header + block.start / 60 * self.HOUR - offset
            height = max(24, (block.end - block.start) / 60 * self.HOUR - 2)
            rect = QRectF(x, y, self.day_width - 8, height)
            if 0 <= block.day < 7:
                for _ in range(4):
                    hits = [pr for pr in prayer_rects[block.day] if rect.intersects(pr)]
                    if not hits:
                        break
                    rect.moveTop(max(pr.bottom() for pr in hits) + 2)
            if rect.bottom() >= header and rect.top() <= h:
                self._draw_block(p, rect, block, kind='deadline', interactive=False)
        for block in self.blocks:
            if block.all_day:
                continue
            x = self.GUTTER + block.day * self.day_width - sx + 4
            lane_width = (self.day_width - 8) / block.lanes
            y = header + block.start / 60 * self.HOUR - offset
            height = max(18, (block.end - block.start) / 60 * self.HOUR - 2)
            rect = QRectF(x + block.lane * lane_width, y, lane_width - 2, height)
            if rect.bottom() >= header and rect.top() <= h:
                self._draw_block(p, rect, block)
        now_y = header + (now.hour + now.minute / 60) * self.HOUR - offset
        day = (now.date() - self.monday).days
        if 0 <= day < 7 and header <= now_y <= h:
            x = self.GUTTER + day * self.day_width - sx
            now_col = QColor(pal['danger'])
            p.setPen(QPen(now_col, 1.8))
            p.drawLine(self.GUTTER, int(now_y), w, int(now_y))
            p.setPen(Qt.NoPen)
            p.setBrush(now_col)
            p.drawEllipse(QRectF(x - 4, now_y - 4, 8, 8))
        p.restore()

        # Fixed day header and time gutter stay visible while scrolling.
        hdr_col = QColor(pal['topbar'])
        hdr_col.setAlpha(235 if pal['light'] else 220)
        p.fillRect(QRectF(0, 0, w, header), hdr_col)
        p.fillRect(QRectF(0, header, self.GUTTER, h - header), hdr_col)
        p.setPen(grid_line)
        p.drawLine(0, int(header), w, int(header))
        p.setPen(QColor(pal['muted']))
        p.setFont(QFont(UI_FONT, 8, QFont.DemiBold))
        p.drawText(QRectF(0, 12, self.GUTTER - 6, 16), Qt.AlignRight, 'TIME')
        if self._all_day_rows:
            p.drawText(QRectF(0, 58, self.GUTTER - 6, 20), Qt.AlignRight, 'ALL DAY')
        p.setFont(QFont(UI_FONT, 8))
        for hour in range(24):
            y = header + hour * self.HOUR - offset
            if header + 4 <= y <= h - 10:
                lbl = '12 PM' if hour == 12 else ('12 AM' if hour == 0 else (f'{hour - 12} PM' if hour > 12 else f'{hour} AM'))
                p.drawText(QRectF(0, y - 6, self.GUTTER - 8, 16), Qt.AlignRight | Qt.AlignVCenter, lbl)
        if 0 <= day < 7 and header + 6 <= now_y <= h - 8:
            pill = QRectF(4, now_y - 9, self.GUTTER - 9, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(pal['danger']))
            p.drawRoundedRect(pill, 9, 9)
            p.setPen(QColor('#FFFFFF'))
            p.setFont(QFont(UI_FONT, 7, QFont.Bold))
            p.drawText(pill, Qt.AlignCenter, now.strftime('%H:%M'))
        p.save()
        p.setClipRect(QRectF(self.GUTTER, 0, w - self.GUTTER, header))
        counts = [0] * 7
        for day_idx in range(7):
            date = self.monday + dt.timedelta(days=day_idx)
            x = self.GUTTER + day_idx * self.day_width - sx
            is_today = date == now.date()
            p.setPen(QColor(pal['accent'] if is_today else pal['muted']))
            p.setFont(QFont(UI_FONT, 8, QFont.Bold))
            p.drawText(QRectF(x, 8, self.day_width, 16), Qt.AlignCenter, date.strftime('%a').upper())
            if is_today:
                circle = QRectF(x + self.day_width / 2 - 14, 26, 28, 28)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(pal['accent_strong']))
                p.drawEllipse(circle)
                p.setPen(QColor(pal['accent_ink']))
                p.setFont(QFont(UI_FONT, 12, QFont.Bold))
                p.drawText(circle, Qt.AlignCenter, str(date.day))
            else:
                p.setPen(QColor(pal['text']))
                p.setFont(QFont(UI_FONT, 13, QFont.DemiBold))
                p.drawText(QRectF(x, 26, self.day_width, 28), Qt.AlignCenter, str(date.day))
        for block in self.blocks:
            if block.all_day:
                rect = QRectF(self.GUTTER + block.day * self.day_width - sx + 4,
                              58 + counts[block.day] * 24, self.day_width - 8, 21)
                self._draw_block(p, rect, block)
                counts[block.day] += 1
        p.restore()

    def _draw_block(self, painter, rect, block, *, kind=None, interactive=True):
        pal = current_palette()
        title = str(block.event.get('summary') or 'Untitled')
        if kind == 'prayer':
            accent_col = QColor(pal['prayer'])
        elif kind == 'deadline':
            accent_col = QColor(pal['warn'])
        elif block.event.get('extendedProperties', {}).get('private', {}).get('annieStudySession'):
            accent_col = QColor(pal['success'])
        else:
            key = ' '.join(title.split()[:2])
            accent_col = QColor(COLORS[zlib.crc32(key.encode()) % len(COLORS)])

        fill = QColor(accent_col)
        fill.setAlpha(46 if pal['light'] else 42)
        border = QColor(accent_col)
        border.setAlpha(115)

        card_path = QPainterPath()
        card_path.addRoundedRect(rect, 8.0, 8.0)
        painter.fillPath(card_path, fill)
        painter.setPen(QPen(border, 1.0))
        painter.drawPath(card_path)

        # Crisp 3px left accent stripe
        painter.save()
        painter.setClipPath(card_path, Qt.IntersectClip)
        painter.fillRect(QRectF(rect.left(), rect.top(), 3.5, rect.height()), accent_col)
        painter.setClipRect(rect.adjusted(7, 2, -5, -2), Qt.IntersectClip)
        painter.setPen(QColor(pal['text']))
        painter.setFont(QFont(UI_FONT, 9, QFont.DemiBold))
        elided = painter.fontMetrics().elidedText(title, Qt.ElideRight, max(20, int(rect.width() - 12)))
        if block.all_day:
            painter.drawText(rect.adjusted(8, 2, -4, -2), Qt.AlignVCenter | Qt.AlignLeft, elided)
        else:
            start = f'{int(block.start)//60:02}:{int(block.start)%60:02}'
            end = f'{int(block.end)//60:02}:{int(block.end)%60:02}'
            painter.drawText(QRectF(rect.left() + 8, rect.top() + 3, rect.width() - 12, 16),
                             Qt.AlignTop | Qt.AlignLeft, elided)
            if rect.height() > 30:
                sub = f'{start}–{end}'
                if rect.height() > 54 and block.event.get('location'):
                    sub += ' · ' + str(block.event['location'])
                painter.setPen(QColor(pal['muted']))
                painter.setFont(QFont(UI_FONT, 8))
                painter.drawText(QRectF(rect.left() + 8, rect.top() + 19, rect.width() - 12, rect.height() - 22),
                                 Qt.AlignTop | Qt.TextWordWrap, sub)
        painter.restore()
        if interactive:
            self._hits.append((rect, block))

    def _hit(self, pos):
        for rect, block in reversed(self._hits):
            if rect.contains(pos) and pos.x() >= self.GUTTER:
                if block.all_day or pos.y() >= self._header_height():
                    return block
        return None

    def mouseMoveEvent(self, event):
        block = self._hit(event.pos())
        self.viewport().setCursor(Qt.PointingHandCursor if block else Qt.ArrowCursor)
        if block:
            ev = block.event
            text = ev.get('summary', 'Untitled') + '\n' + str(ev.get('start', {}).get('dateTime') or 'All day')
            if ev.get('location'):
                text += '\n' + ev['location']
            if ev.get('extendedProperties', {}).get('private', {}).get('annieStudySession'):
                text += '\n' + ev.get('description', '')
            QToolTip.showText(event.globalPos(), text, self)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event):
        block = self._hit(event.pos())
        if event.button() == Qt.LeftButton and block:
            self.selected.emit(block.event.get('summary', 'Class'))


class WeekFetch(QThread):
    loaded = pyqtSignal(object, object, str)

    def __init__(self, monday, parent=None):
        super().__init__(parent)
        self.monday = monday

    def run(self):
        try:
            from annie.calendar_service import list_events
            start = dt.datetime.combine(self.monday, dt.time(), TZ)
            events = list_events(start, start + dt.timedelta(days=7), interactive=False,
                                 raise_errors=True, paginate=True)
            self.loaded.emit(self.monday, events, '')
        except Exception:
            self.loaded.emit(self.monday, [], 'Could not refresh calendar. Check your connection and try again.')


class EliteTimetableView(QWidget):
    select_class = pyqtSignal(str)
    events_loaded = pyqtSignal(object)

    def __init__(self, parent=None, *, root=None):
        super().__init__(parent)
        self.monday = dt.datetime.now(TZ).date()
        self.monday -= dt.timedelta(days=self.monday.weekday())
        self._cache = {}
        self._worker = None
        self._pending = None
        self._study_store = None
        self._local_calendar = LocalCalendarStore(root)
        self._events = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        nav = QHBoxLayout()
        nav.setSpacing(6)
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title_box.addWidget(label('Weekly schedule', 'section'))
        self.subtitle_lbl = label('Classes, focused study, prayer times and deadlines — all in one clear view.', 'muted')
        self.subtitle_lbl.setWordWrap(True)
        title_box.addWidget(self.subtitle_lbl)
        nav.addLayout(title_box, 1)
        self.heading = role(QLabel(), 'calendarHeading')
        for text, callback in (('Today', self._today), ('‹', lambda: self._change_week(-1)),
                               ('›', lambda: self._change_week(1))):
            button = QPushButton(text)
            button.clicked.connect(callback)
            button.setToolTip({'‹': 'Previous week', '›': 'Next week'}.get(text, text))
            nav.addWidget(button)
        nav.addWidget(self.heading)
        refresh_btn = role(QPushButton('↻'), 'quiet')
        refresh_btn.setToolTip('Refresh calendar')
        refresh_btn.clicked.connect(lambda: self._refresh(force=True))
        nav.addWidget(refresh_btn)
        layout.addLayout(nav)
        self.status = QLabel('Open Schedule to load your calendar.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        body = QHBoxLayout()
        body.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(6)
        self.grid_frame = role(QFrame(), 'panel')
        grid_box = QVBoxLayout(self.grid_frame)
        grid_box.setContentsMargins(1, 1, 1, 1)
        self.grid = WeekGrid()
        self.grid.selected.connect(self.select_class)
        grid_box.addWidget(self.grid, 1)
        left.addWidget(self.grid_frame, 1)
        self.day_choice = QComboBox()
        self.day_choice.setAccessibleName('Day of the selected week')
        self.day_choice.currentIndexChanged.connect(self._populate_day)
        left.addWidget(self.day_choice)
        self.day_events = QListWidget()
        self.day_events.setAccessibleName('Events in the selected day')
        self.day_events.itemActivated.connect(self._activate_day_event)
        left.addWidget(self.day_events, 1)
        self.day_choice.hide()
        self.day_events.hide()
        body.addLayout(left, 1)

        # Right-hand "This week" summary sidebar (Screenshot 4)
        self.side_panel = role(QFrame(), 'panel')
        self.side_panel.setFixedWidth(246)
        side = QVBoxLayout(self.side_panel)
        side.setContentsMargins(14, 14, 14, 14)
        side.setSpacing(10)
        side.addWidget(label('This week', 'section'))
        sub_side = label("A quick look at what's ahead", 'muted')
        sub_side.setWordWrap(True)
        side.addWidget(sub_side)

        coming_card = role(QFrame(), 'insetCard')
        coming_box = QVBoxLayout(coming_card)
        coming_box.setContentsMargins(11, 10, 11, 10)
        coming_box.setSpacing(4)
        coming_box.addWidget(label('COMING UP', 'eyebrow'))
        self.coming_up_title = label('No upcoming session today', 'section')
        self.coming_up_title.setWordWrap(True)
        self.coming_up_meta = label('Open schedule or start a study block', 'muted')
        self.coming_up_meta.setWordWrap(True)
        coming_box.addWidget(self.coming_up_title)
        coming_box.addWidget(self.coming_up_meta)
        side.addWidget(coming_card)

        side.addWidget(label('Upcoming deadlines', 'section'))
        self._deadlines_box = QVBoxLayout()
        self._deadlines_box.setSpacing(6)
        side.addLayout(self._deadlines_box)

        balance_card = role(QFrame(), 'insetCard')
        bal_box = QVBoxLayout(balance_card)
        bal_box.setContentsMargins(11, 10, 11, 10)
        bal_box.setSpacing(5)
        bal_box.addWidget(label('Weekly balance', 'section'))
        self.balance_hours = label('0h 00m', 'lectureTitle')
        bal_box.addWidget(self.balance_hours)
        self.balance_progress = QProgressBar()
        self.balance_progress.setRange(0, 100)
        self.balance_progress.setValue(0)
        self.balance_progress.setTextVisible(False)
        self.balance_progress.setFixedHeight(6)
        bal_box.addWidget(self.balance_progress)
        self.balance_meta = label('0 study blocks this week', 'muted')
        self.balance_meta.setWordWrap(True)
        bal_box.addWidget(self.balance_meta)
        side.addWidget(balance_card)

        side.addStretch(1)
        pace = role(QFrame(), 'prayerMiniCard')
        pace_box = QVBoxLayout(pace)
        pace_box.setContentsMargins(11, 9, 11, 9)
        pace_box.setSpacing(2)
        pace_box.addWidget(label('Keep your pace', 'prayerMiniTitle'))
        pace_note = label('Classes and prayer blocks are protected automatically.', 'prayerMiniSub')
        pace_note.setWordWrap(True)
        pace_box.addWidget(pace_note)
        side.addWidget(pace)
        body.addWidget(self.side_panel)
        layout.addLayout(body, 1)

        footer = QHBoxLayout()
        self.tz_lbl = label('UTC+05', 'muted')
        footer.addWidget(self.tz_lbl, 1)
        for title, method in (('Add local class', lambda: self._edit_local()),
                              ('Edit local class', self._choose_local),
                              ('Add to Google', self._open_add), ('Google ↗', self._open_calendar)):
            button = QPushButton(title)
            button.clicked.connect(method)
            footer.addWidget(button)
        layout.addLayout(footer)
        self._update_heading()
        self.refresh_overlays()
        self.initial_scroll = QTimer(self, singleShot=True, interval=0)
        self.initial_scroll.timeout.connect(self._scroll_to_morning)
        self.initial_scroll.start()

    def _scroll_to_morning(self):
        self.grid.verticalScrollBar().setValue(8 * self.grid.HOUR)

    def _update_heading(self):
        end = self.monday + dt.timedelta(days=6)
        self.heading.setText(f'{self.monday:%d %b} – {end:%d %b %Y}')
        today = dt.datetime.now(TZ).date()
        self.day_choice.blockSignals(True)
        self.day_choice.clear()
        for index in range(7):
            day = self.monday + dt.timedelta(days=index)
            self.day_choice.addItem(day.strftime('%A, %d %B'), index)
        self.day_choice.setCurrentIndex((today - self.monday).days if self.monday <= today <= end else 0)
        self.day_choice.blockSignals(False)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = event.size().width()
        compact = w < 860
        self.grid_frame.setVisible(not compact)
        self.grid.setVisible(not compact)
        self.day_choice.setVisible(compact)
        self.day_events.setVisible(compact)
        self.side_panel.setVisible(w >= 920)
        self.subtitle_lbl.setVisible(w >= 680)
        self.tz_lbl.setVisible(w >= 660)

    def refresh_overlays(self):
        root = Path(self._local_calendar.path).parent
        prayer_blocks = []
        deadline_blocks = []
        open_deadlines = []

        # Prayer overlays from local cache
        try:
            from annie.prayer_times import NAMES, PRAYERS, PrayerStore
            ps = PrayerStore(root)
            cache = ps.cache(ps.settings())
            by_day = {row['date']: row for row in (cache or {}).get('days', ())}
            for day_idx in range(7):
                day_iso = (self.monday + dt.timedelta(days=day_idx)).isoformat()
                row = by_day.get(day_iso)
                if not row:
                    continue
                for pname in PRAYERS:
                    raw_ts = row.get('times', {}).get(pname)
                    if not raw_ts:
                        continue
                    when = dt.datetime.fromisoformat(raw_ts).astimezone(TZ)
                    start_m = when.hour * 60 + when.minute
                    prayer_blocks.append(CalendarBlock(
                        {'summary': f'Prayer · {NAMES.get(pname, pname)}'},
                        day_idx, start_m, min(1440, start_m + 20),
                    ))
        except Exception:
            prayer_blocks = []

        # Deadline overlays & right-hand summary list
        try:
            from annie.deadlines import DeadlineStore
            for d in DeadlineStore(root).load():
                if d.get('status', 'open') != 'open':
                    continue
                due = dt.datetime.fromisoformat(d['due_at']).astimezone(TZ)
                open_deadlines.append((due, d))
                day_idx = (due.date() - self.monday).days
                if 0 <= day_idx < 7:
                    due_m = max(0, min(1440, due.hour * 60 + due.minute))
                    if due_m <= 1395:
                        start_m, end_m = due_m, due_m + 45
                    else:
                        end_m = max(45, due_m)
                        start_m = max(0, end_m - 45)
                    deadline_blocks.append(CalendarBlock(
                        {'summary': f"Due: {d.get('title', 'Deadline')}", 'location': d.get('course', '')},
                        day_idx, start_m, end_m,
                    ))
        except Exception:
            open_deadlines = []
            deadline_blocks = []

        self.grid.set_overlays(prayer_blocks, deadline_blocks)

        # Populate side_panel "Upcoming deadlines"
        if hasattr(self, '_deadlines_box'):
            while self._deadlines_box.count():
                item = self._deadlines_box.takeAt(0)
                w = item.widget()
                if w:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()
            open_deadlines.sort(key=lambda pair: pair[0])
            if not open_deadlines:
                empty = label('No open deadlines saved.', 'muted')
                empty.setWordWrap(True)
                self._deadlines_box.addWidget(empty)
            else:
                for due, d in open_deadlines[:3]:
                    row_f = role(QFrame(), 'insetCard')
                    row_l = QHBoxLayout(row_f)
                    row_l.setContentsMargins(8, 7, 8, 7)
                    row_l.setSpacing(8)
                    badge = role(QLabel(f"{due:%a}\n{due.day}"), 'dateBadge')
                    badge.setAlignment(Qt.AlignCenter)
                    badge.setFixedSize(36, 36)
                    row_l.addWidget(badge)
                    info = QVBoxLayout()
                    info.setSpacing(1)
                    t = label(str(d.get('title') or 'Deadline'), 'section')
                    t.setWordWrap(True)
                    m = label(f"{d.get('course') or 'Course'} · {due:%H:%M}", 'muted')
                    info.addWidget(t)
                    info.addWidget(m)
                    row_l.addLayout(info, 1)
                    self._deadlines_box.addWidget(row_f)

        # Populate side_panel "COMING UP" + "Weekly balance"
        if hasattr(self, 'coming_up_title'):
            now = dt.datetime.now(TZ)
            upcoming = []
            for ev in self._events:
                interval = _event_interval(ev)
                if interval and interval[1] > now and interval[0].date() == now.date() and ev.get('status') != 'cancelled':
                    upcoming.append((interval[0], interval[1], ev))
            if upcoming:
                upcoming.sort(key=lambda x: x[0])
                s0, e0, ev = upcoming[0]
                self.coming_up_title.setText(str(ev.get('summary') or 'Class'))
                mins = max(1, int((e0 - s0).total_seconds() // 60))
                self.coming_up_meta.setText(f'Today · {s0:%H:%M} ({mins} min)')
            else:
                self.coming_up_title.setText('Clear schedule ahead')
                self.coming_up_meta.setText('No remaining events today')

        if hasattr(self, 'balance_hours'):
            secs = 0
            blocks_count = 0
            if self._study_store is not None:
                try:
                    w_start = dt.datetime.combine(self.monday, dt.time(), TZ).timestamp()
                    w_end = dt.datetime.combine(self.monday + dt.timedelta(days=7), dt.time(), TZ).timestamp()
                    secs = int(self._study_store.totals(w_start, w_end))
                    blocks_count = sum(1 for row in self._study_store.history(100)
                                       if w_start <= row.get('started', 0) < w_end)
                except Exception:
                    secs, blocks_count = 0, 0
            else:
                study_evs = [b for b in self.grid.blocks if b.event.get('extendedProperties', {}).get('private', {}).get('annieStudySession')]
                blocks_count = len(study_evs)
                secs = int(sum((b.end - b.start) * 60 for b in study_evs))
            hrs, rem = divmod(max(0, secs), 3600)
            mins = rem // 60
            self.balance_hours.setText(f'{hrs}h {mins:02}m')
            self.balance_progress.setValue(min(100, int(100 * secs / max(1, 10 * 3600))))
            self.balance_meta.setText(f'{blocks_count} study block(s) logged this week')

    def _populate_day(self, *_):
        self.day_events.clear()
        for block in self.grid.blocks:
            if block.day != self.day_choice.currentIndex():
                continue
            event = block.event
            summary = event.get('summary') or 'Untitled event'
            timestamp = 'All day' if block.all_day else f'{int(block.start) // 60:02d}:{int(block.start) % 60:02d}'
            source = 'Local' if event.get('annie_source') == 'local' else 'Google / study'
            item = QListWidgetItem(f'{timestamp} · {summary} · {source}')
            item.setData(Qt.UserRole, event)
            self.day_events.addItem(item)

    def _activate_day_event(self, item):
        event = item.data(Qt.UserRole)
        if event.get('annie_source') == 'local':
            self._edit_local(event)
        elif event.get('summary'):
            self.select_class.emit(event['summary'])

    def set_study_store(self, store):
        self._study_store = store
        self.reload_local_sessions()

    def reload_local_sessions(self):
        """Merge durable sessions with the cached week, without another network call."""
        events = list(self._cache.get(self.monday, (0, []))[1])
        if self._study_store is not None:
            local = self._study_store.calendar_events(self.monday, self.monday + dt.timedelta(days=7))
            local_ids = {event['id'] for event in local}
            session_ids = {event['extendedProperties']['private']['annieStudySession'] for event in local}
            events = [event for event in events if event.get('id') not in local_ids and
                      event.get('extendedProperties', {}).get('private', {}).get('annieStudySession') not in session_ids]
            events.extend(local)
        events.extend(self._local_events(self.monday))
        self._events = events
        self.grid.set_events(events, self.monday)
        self.refresh_overlays()
        self._populate_day()
        return events

    def _change_week(self, direction):
        self.monday += dt.timedelta(days=7 * direction)
        self._update_heading()
        self._refresh()

    def _today(self):
        today = dt.datetime.now(TZ).date()
        self.monday = today - dt.timedelta(days=today.weekday())
        self._update_heading()
        self._refresh()
        self.grid.verticalScrollBar().setValue(8 * self.grid.HOUR)

    def _refresh(self, force=False):
        from annie.calendar_service import is_connected
        if not is_connected():
            self._cache.clear()
            self.reload_local_sessions()
            self._emit_current_events()
            self.status.setText('Google Calendar is disconnected. Local classes and study sessions are available.')
            return
        events = self.reload_local_sessions()
        cached = self._cache.get(self.monday)
        if cached:
            self.status.setText('No events this week.' if not events else '')
            if not force and time.monotonic() - cached[0] < 300:
                self._emit_current_events()
                return
        if self._worker is not None:
            if self._worker.monday != self.monday:
                self._pending = self.monday
            return
        self.status.setText('Refreshing calendar…')
        self._worker = WeekFetch(self.monday)
        self._worker.loaded.connect(self._loaded)
        self._worker.finished.connect(self._finished)
        self._worker.start()

    def _emit_current_events(self):
        today = dt.datetime.now(TZ).date()
        monday = today - dt.timedelta(days=today.weekday())
        remote = list(self._cache.get(monday, (0, []))[1])
        self.events_loaded.emit(remote + self._local_events(monday))

    def _local_events(self, monday):
        try:
            return self._local_calendar.events(monday)
        except (OSError, sqlite3.Error):
            self.status.setText('Could not read local classes. Reopen Schedule to retry.')
            return []

    def _loaded(self, monday, events, error):
        from annie.calendar_service import is_connected
        if not is_connected():
            self._refresh()
            return
        if not error:
            self._cache[monday] = (time.monotonic(), events)
            if len(self._cache) > 8:
                oldest = min(self._cache, key=lambda key: self._cache[key][0])
                del self._cache[oldest]
        else:
            self._cache.pop(monday, None)
        self._emit_current_events()
        if monday != self.monday:
            return
        if error:
            self.reload_local_sessions()
            self.status.setText(error)
        else:
            events = self.reload_local_sessions()
            self.status.setText('No events this week.' if not events else '')

    def _finished(self):
        worker = self._worker
        self._worker = None
        if worker:
            worker.deleteLater()
        if self._pending is not None:
            self._pending = None
            self._refresh()

    def has_running_job(self):
        return self._worker is not None

    def stop_background(self):
        self._pending = None
        worker = self._worker
        self._worker = None
        if worker is None:
            return
        for sig, slot in ((worker.loaded, self._loaded), (worker.finished, self._finished)):
            try:
                sig.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        worker.requestInterruption()
        if worker.isRunning():
            _RETIRED_WORKERS.add(worker)
            worker.finished.connect(lambda w=worker: (_RETIRED_WORKERS.discard(w), w.deleteLater()))
        else:
            worker.deleteLater()

    def _open_add(self):
        from annie.gui.meeting_window import EliteAddClassModal
        dialog = EliteAddClassModal(self, default_date=self.monday)
        dialog.event_added.connect(lambda _: self._refresh(force=True))
        dialog.exec_()

    def _choose_local(self):
        events = [event for event in self._events if event.get('annie_source') == 'local']
        if not events:
            self.status.setText('There are no local classes in this week.')
            return
        from PyQt5.QtWidgets import QInputDialog
        options = [f"{_event_interval(item)[0]:%a %H:%M} · {item['summary']} · {index + 1}"
                   for index, item in enumerate(events)]
        selected, accepted = QInputDialog.getItem(self, 'Edit local class', 'Class', options, editable=False)
        if accepted:
            self._edit_local(events[options.index(selected)])

    def _edit_local(self, event=None):
        dialog = QDialog(self)
        dialog.setWindowTitle('Edit local class' if event else 'Add local class')
        form = QFormLayout(dialog)
        title = QLineEdit(event.get('summary', '') if event else '')
        location = QLineEdit(event.get('location', '') if event else '')
        start, end = QDateTimeEdit(), QDateTimeEdit()
        day = self.monday + dt.timedelta(days=max(0, self.day_choice.currentIndex()))
        first = dt.datetime.combine(day, dt.time(hour=9), TZ)
        interval = _event_interval(event) if event else (first, first + dt.timedelta(hours=1))
        for widget, value in zip((start, end), interval):
            widget.setCalendarPopup(True)
            widget.setDisplayFormat('dd MMM yyyy HH:mm')
            widget.setDateTime(QDateTime.fromString(value.strftime('%Y-%m-%dT%H:%M'), 'yyyy-MM-ddTHH:mm'))
        form.addRow('Title', title)
        form.addRow('Location', location)
        form.addRow('Starts (UTC+05)', start)
        form.addRow('Ends (UTC+05)', end)
        status = label('')
        status.setWordWrap(True)
        form.addRow(status)
        actions = QHBoxLayout()
        save = role(QPushButton('Save local class'), 'primary')
        cancel = QPushButton('Cancel')
        cancel.clicked.connect(dialog.reject)
        actions.addWidget(cancel)
        actions.addWidget(save)

        def commit():
            values = [dt.datetime.fromisoformat(widget.dateTime().toString('yyyy-MM-ddTHH:mm') + '+05:00')
                      for widget in (start, end)]
            try:
                self._local_calendar.save(title=title.text(), location=location.text(),
                                          start=values[0], end=values[1],
                                          identity=event['id'] if event else None)
            except (OSError, ValueError, sqlite3.Error) as exc:
                status.setText(str(exc))
                return
            dialog.accept()
        save.clicked.connect(commit)

        def remove():
            if QMessageBox.question(dialog, 'Remove local class', 'Remove this class from your local calendar?') == QMessageBox.Yes:
                try:
                    self._local_calendar.delete(event['id'])
                except (OSError, sqlite3.Error) as exc:
                    status.setText(str(exc))
                    return
                dialog.accept()
        if event:
            delete = QPushButton('Remove')
            delete.clicked.connect(remove)
            actions.addWidget(delete)
        form.addRow(actions)
        apply_theme(dialog)
        if dialog.exec_() == QDialog.Accepted:
            self.reload_local_sessions()
            self._emit_current_events()

    @staticmethod
    def _open_calendar():
        import webbrowser
        webbrowser.open('https://calendar.google.com')
