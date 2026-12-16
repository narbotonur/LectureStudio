"""Annotate one lecture and reveal timestamped strokes during playback."""
import io
from pathlib import Path

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QImageReader, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from annie.gui.design import apply_theme, button, label
from annie.gui.lecture_library import playback_time
from annie.lecture_ink import COLORS, InkStore


class SlidePages:
    def __init__(self, path):
        self.pdf = None
        self.image = QImage()
        if path.suffix.lower() == '.pdf':
            import pypdfium2
            self.pdf = pypdfium2.PdfDocument(str(path))
        else:
            reader = QImageReader(str(path))
            reader.setAutoTransform(True)
            size = reader.size()
            if size.width() > 1800 or size.height() > 1800:
                reader.setScaledSize(size.scaled(QSize(1800, 1800), Qt.KeepAspectRatio))
            self.image = reader.read()
            if self.image.isNull():
                raise ValueError('The slide image could not be read.')

    def __len__(self):
        return len(self.pdf) if self.pdf is not None else 1

    def render(self, index):
        if self.pdf is None:
            return self.image
        page = self.pdf[index]
        try:
            bitmap = page.render(scale=min(2, 1800 / max(page.get_size())))
            try:
                target = io.BytesIO()
                bitmap.to_pil().save(target, format='PNG')
                return QImage.fromData(target.getvalue())
            finally:
                bitmap.close()
        finally:
            page.close()

    def close(self):
        if self.pdf is not None:
            self.pdf.close()


class InkCanvas(QWidget):
    committed = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(300, 260)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName('Draw over the lecture slide')
        self.image = QImage()
        self.strokes = []
        self.points = []
        self.color = COLORS[0]

    def _paper(self):
        bounds = self.size() - QSize(16, 16)
        size = self.image.size() if not self.image.isNull() else QSize(16, 9)
        size.scale(bounds, Qt.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
                      size.width(), size.height())

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        paper = self._paper()
        painter.fillRect(paper, QColor('white'))
        if not self.image.isNull():
            painter.drawImage(paper, self.image)
        strokes = self.strokes + ([{'points': self.points, 'color': self.color}] if self.points else [])
        painter.setClipRect(paper)
        for stroke in strokes:
            points = [QPointF(paper.left() + point[0] * paper.width(), paper.top() + point[1] * paper.height())
                      for point in stroke['points']]
            pen = QPen(QColor(stroke['color']), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            if len(points) == 1:
                painter.drawPoint(points[0])
            else:
                path = QPainterPath(points[0])
                for point in points[1:]:
                    path.lineTo(point)
                painter.drawPath(path)

    def _point(self, point):
        paper = self._paper()
        x = (point.x() - paper.left()) / paper.width()
        y = (point.y() - paper.top()) / paper.height()
        return [round(max(0, min(1, x)), 4), round(max(0, min(1, y)), 4)]

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._paper().contains(event.localPos()):
            self.points = [self._point(event.localPos())]
            self.update()

    def mouseMoveEvent(self, event):
        if self.points:
            point = self._point(event.localPos())
            if self.points[-1] != point and len(self.points) < 1200:
                self.points.append(point)
                self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.points:
            points, self.points = self.points, []
            self.committed.emit(points)
            self.update()


class AnnotationDialog(QDialog):
    def __init__(self, root, identity, annotation_time, playback, seek, play, parent=None):
        super().__init__(parent)
        self.store = InkStore(root, identity)
        self.state = self.store.load()
        self.annotation_time = annotation_time
        self.playback, self.seek, self.play = playback, seek, play
        self.pages, self.page = None, 0
        self.setWindowTitle('Lecture annotations')
        self.resize(850, 645)
        self.setAttribute(Qt.WA_DeleteOnClose)
        layout = QVBoxLayout(self)
        layout.addWidget(label('Lecture annotations', 'title'))
        row = QHBoxLayout()
        self.attach = button('Attach slides…', self._attach)
        self.previous = button('Previous page', lambda: self._display(self.page - 1))
        self.next = button('Next page', lambda: self._display(self.page + 1))
        self.page_label = label('')
        self.color = QComboBox()
        for title, value in zip(('Blue', 'Red', 'Green', 'Black'), COLORS):
            self.color.addItem(title, value)
        self.color.currentIndexChanged.connect(self._set_color)
        for item in (self.attach, self.previous, self.page_label, self.next, self.color):
            row.addWidget(item)
        row.addStretch(1)
        layout.addLayout(row)
        self.canvas = InkCanvas()
        self.canvas.committed.connect(self._add)
        layout.addWidget(self.canvas, 1)
        row = QHBoxLayout()
        self.clock = label('')
        self.follow = QCheckBox('Reveal ink with audio')
        self.follow.toggled.connect(self.update_position)
        self.undo = button('Undo last stroke', self._undo)
        self.jump = button('Jump to last ink', self._jump)
        for item in (button('Play / pause audio', self.play), self.jump, self.follow, self.clock, self.undo):
            row.addWidget(item)
        layout.addLayout(row)
        self.status = label('Attach a PDF or draw on the blank page. Strokes use the current audio time.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addWidget(button('Close', self.close), alignment=Qt.AlignRight)
        if self.state['asset']:
            self._open(self.store.folder / self.state['asset'])
        self._display(0)
        apply_theme(self)

    def _set_color(self):
        self.canvas.color = self.color.currentData()

    def _open(self, path):
        try:
            self.pages = SlidePages(path)
        except Exception as exc:
            self.status.setText(f'Could not open the attached slides. {exc}')

    def _attach(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Attach slides', '', 'Slides (*.pdf *.png *.jpg *.jpeg *.webp *.bmp)')
        if not path:
            return
        try:
            if Path(path).stat().st_size > (80 << 20):
                raise ValueError('Choose a PDF or slide image up to 80 MB.')
            preview = SlidePages(Path(path))
            try:
                preview.render(0)
            finally:
                preview.close()
            copied = self.store.attach(self.state, path)
            self.state['asset'] = copied.name
            self._open(copied)
            self._display(0)
        except Exception as exc:
            self.status.setText(str(exc))

    def _display(self, page, *, refresh=True):
        total = len(self.pages) if self.pages else 1
        if not 0 <= page < total:
            return
        try:
            self.canvas.image = self.pages.render(page) if self.pages else QImage()
        except Exception as exc:
            self.status.setText(f'Could not render page {page + 1}. {exc}')
            return
        self.page = page
        self.page_label.setText(f'{page + 1} / {total}' if self.pages else 'Blank canvas')
        if refresh:
            self.update_position()

    def update_position(self, *_):
        playback = self.playback()
        following = self.follow.isChecked()
        if following:
            active = max((stroke for stroke in reversed(self.state['strokes'])
                          if stroke['time'] is not None and stroke['time'] <= playback),
                         key=lambda stroke: stroke['time'], default=None)
            if active and active['page'] != self.page:
                self._display(active['page'], refresh=False)
        total = len(self.pages) if self.pages else 1
        self.previous.setEnabled(not following and self.page > 0)
        self.next.setEnabled(not following and self.page + 1 < total)
        ink = [stroke for stroke in self.state['strokes'] if stroke['page'] == self.page]
        self.canvas.strokes = [stroke for stroke in ink if not following or
                               stroke['time'] is None or stroke['time'] <= playback]
        self.canvas.setEnabled(not following and (self.pages is not None or not self.state['asset']))
        self.canvas.update()
        self.attach.setEnabled(not self.state['asset'] and not self.state['strokes'])
        self.undo.setEnabled(bool(ink) and not following)
        self.jump.setEnabled(any(stroke['time'] is not None for stroke in ink))
        self.clock.setText(playback_time(max(0, playback)))

    def _write(self, strokes):
        try:
            state = {**self.state, 'strokes': strokes}
            self.store.save(state)
            self.state = state
            self.status.setText('Annotations saved.')
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
        self.update_position()

    def _add(self, points):
        time = self.annotation_time()
        self._write([*self.state['strokes'], {'page': self.page, 'time': time,
                                             'color': self.canvas.color, 'points': points}])

    def _undo(self):
        strokes = self.state['strokes'].copy()
        index = next((index for index in range(len(strokes) - 1, -1, -1)
                      if strokes[index]['page'] == self.page), None)
        if index is not None:
            strokes.pop(index)
            self._write(strokes)

    def _jump(self):
        time = next((stroke['time'] for stroke in reversed(self.state['strokes'])
                     if stroke['page'] == self.page and stroke['time'] is not None), None)
        if time is not None:
            self.seek(time)
            self.update_position()

    def closeEvent(self, event):
        if self.pages:
            self.pages.close()
            self.pages = None
        super().closeEvent(event)
