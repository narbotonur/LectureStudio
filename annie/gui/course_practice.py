"""Choose study sources and work through a quiz one question at a time."""
from pathlib import Path

from PyQt5.QtCore import QThread, Qt, pyqtSignal
from PyQt5.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLineEdit,
                             QListWidget, QListWidgetItem, QPlainTextEdit, QStackedWidget,
                             QVBoxLayout, QWidget)

from annie.course_practice import EXTENSIONS, MAX_SOURCES, make_quiz
from annie.gui.design import apply_theme, button, label
from annie.lecture_archive import library_entries


class QuizJob(QThread):
    result = pyqtSignal(list, str)

    def __init__(self, parent, archives, files, topic, provider):
        super().__init__(parent)
        self.inputs = archives, files, topic, provider

    def run(self):
        try:
            self.result.emit(make_quiz(*self.inputs), '')
        except ValueError as exc:
            self.result.emit([], str(exc))
        except Exception:
            self.result.emit([], 'Could not generate a quiz from these sources.')


class CoursePracticeDialog(QDialog):
    def __init__(self, root, lecture_id, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Practice from sources')
        self.resize(670, 550)
        self.job = None
        self.questions = []
        self.missed = []
        layout = QVBoxLayout(self)
        layout.addWidget(label('Practice from sources', 'title'))
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.status = label('')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addWidget(button('Close', self.reject), alignment=Qt.AlignRight)

        self.setup = QWidget()
        setup = QVBoxLayout(self.setup)
        setup.setContentsMargins(0, 0, 0, 0)
        setup.addWidget(label('Choose up to eight lectures or files. Only checked sources are used.'))
        self.sources = QListWidget()
        self.sources.setAccessibleName('Quiz sources')
        setup.addWidget(self.sources, 1)
        entries = sorted(library_entries(root), key=lambda row: row[1].get('lecture_date') or '', reverse=True)
        for path, doc in entries:
            if doc['segments'] or doc.get('notes', '').strip():
                description = ' · '.join(part for part in (
                    doc.get('title') or doc['source_name'], doc.get('course'), doc.get('lecture_date')) if part)
                self._source(path, description, 'lecture', doc['id'] == lecture_id)
        setup.addWidget(button('Add PDF, slides, or notes…', self._add_files), alignment=Qt.AlignLeft)
        self.topic = QLineEdit(placeholderText='Topic to focus on (optional)')
        self.topic.setMaxLength(160)
        setup.addWidget(self.topic)
        row = QHBoxLayout()
        self.provider = QComboBox()
        self.provider.addItem('Ollama · on this computer', 'ollama')
        self.provider.addItem('Gemini · sends selected excerpts', 'gemini')
        row.addWidget(self.provider, 1)
        self.generate = button('Generate quiz', self._generate, 'primary')
        row.addWidget(self.generate)
        setup.addLayout(row)
        self.pages.addWidget(self.setup)

        self.practice = QWidget()
        body = QVBoxLayout(self.practice)
        body.setContentsMargins(0, 0, 0, 0)
        self.progress = label('')
        self.question = label('', 'section')
        self.question.setTextFormat(Qt.PlainText)
        self.question.setWordWrap(True)
        self.answer = QPlainTextEdit()
        self.answer.setPlaceholderText('Write your answer before revealing the comparison.')
        self.evidence = QPlainTextEdit()
        self.evidence.setReadOnly(True)
        for widget in (self.progress, self.question, self.answer, self.evidence):
            body.addWidget(widget)
        self.reveal = button('Reveal answer', self._reveal, 'primary')
        self.correct = button('Got it', lambda: self._next(True), 'primary')
        self.again = button('Review again', lambda: self._next(False))
        self.retry = button('Retry missed questions', self._retry, 'primary')
        self.new_quiz = button('Choose sources', self._reset)
        row = QHBoxLayout()
        for widget in (self.reveal, self.correct, self.again, self.retry, self.new_quiz):
            row.addWidget(widget)
        body.addLayout(row)
        self.pages.addWidget(self.practice)
        apply_theme(self)

    def _source(self, path, title, kind, checked=False):
        item = QListWidgetItem(title)
        item.setData(Qt.UserRole, (str(path), kind))
        item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.sources.addItem(item)

    def _add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, 'Choose course files', '',
                    'Study files (' + ' '.join('*' + extension for extension in sorted(EXTENSIONS)) + ')')
        existing = {self.sources.item(i).data(Qt.UserRole)[0] for i in range(self.sources.count())}
        for path in files:
            if path not in existing:
                self._source(path, Path(path).name, 'file', True)

    def _generate(self):
        choices = [self.sources.item(index) for index in range(self.sources.count())]
        selected = [item.data(Qt.UserRole) for item in choices if item.checkState() == Qt.Checked]
        if not 1 <= len(selected) <= MAX_SOURCES:
            self.status.setText(f'Check between 1 and {MAX_SOURCES} sources.')
            return
        archives = [path for path, kind in selected if kind == 'lecture']
        files = [path for path, kind in selected if kind == 'file']
        self.job = QuizJob(self, archives, files, self.topic.text(), self.provider.currentData())
        self.job.result.connect(self._result)
        self.job.finished.connect(self._finished)
        self.setup.setEnabled(False)
        self.status.setText('Reading the selected material and checking source quotes…')
        self.job.start()

    def _result(self, questions, error):
        self.status.setText(error)
        if questions:
            self._begin(questions)

    def _finished(self):
        self.job.deleteLater()
        self.job = None
        self.setup.setEnabled(True)

    def reject(self):
        if self.job:
            self.status.setText('Wait for the quiz request to finish before closing.')
        else:
            super().reject()

    def _begin(self, questions):
        self.questions, self.missed, self.index = questions, [], 0
        self.pages.setCurrentWidget(self.practice)
        self._current()

    def _current(self):
        self.progress.setText(f'Question {self.index + 1} of {len(self.questions)}')
        self.question.setText(self.questions[self.index].prompt)
        self.answer.clear()
        self.answer.setReadOnly(False)
        self.answer.show()
        self.answer.setFocus()
        self.evidence.hide()
        self.reveal.show()
        for widget in (self.correct, self.again, self.retry, self.new_quiz):
            widget.hide()

    def _reveal(self):
        question = self.questions[self.index]
        self.evidence.setPlainText(f'{question.answer}\n\n{question.source}\n“{question.quote}”')
        self.evidence.show()
        self.answer.setReadOnly(True)
        self.reveal.hide()
        self.correct.show()
        self.again.show()

    def _next(self, correct):
        if not correct:
            self.missed.append(self.questions[self.index])
        self.index += 1
        if self.index < len(self.questions):
            self._current()
            return
        self.progress.setText('Quiz completed')
        self.question.setText(f'{len(self.questions) - len(self.missed)} of {len(self.questions)} marked “Got it”')
        self.answer.hide()
        self.evidence.setPlainText('\n'.join(f'• {question.prompt}' for question in self.missed))
        self.evidence.setVisible(bool(self.missed))
        self.correct.hide()
        self.again.hide()
        self.retry.setVisible(bool(self.missed))
        self.new_quiz.show()

    def _retry(self):
        self._begin(self.missed)

    def _reset(self):
        self.pages.setCurrentWidget(self.setup)
