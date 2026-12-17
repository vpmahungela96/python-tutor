"""Panels for the exercise types that aren't "write code":
put lines in order, quiz questions, and predicting the output."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
                               QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from .editor import code_font
from .theme import theme


class OrderPanel(QWidget):
    """Drag lines (or use the buttons / Alt+arrows) into the right order."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        info = QLabel("Put the lines in the right order: drag them, or select a line and "
                      "use the buttons (or Alt+↑ / Alt+↓). Then click ✓ Check.")
        info.setWordWrap(True)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setSpacing(2)
        self.list.model().rowsMoved.connect(lambda *_: self.changed.emit())
        self.up_btn = QPushButton("↑ Move up")
        self.up_btn.clicked.connect(lambda: self.move(-1))
        self.down_btn = QPushButton("↓ Move down")
        self.down_btn.clicked.connect(lambda: self.move(1))
        QShortcut(QKeySequence("Alt+Up"), self.list, lambda: self.move(-1), context=Qt.WidgetShortcut)
        QShortcut(QKeySequence("Alt+Down"), self.list, lambda: self.move(1), context=Qt.WidgetShortcut)

        buttons = QHBoxLayout()
        buttons.addWidget(self.up_btn)
        buttons.addWidget(self.down_btn)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(info)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        theme.changed.connect(self._restyle)
        self.set_font_size(12)

    def _restyle(self) -> None:
        self.list.setStyleSheet(
            f"QListWidget {{ background: {theme.hex('editor_bg')}; color: {theme.hex('editor_fg')}; }}"
            f"QListWidget::item {{ border: 1px solid {theme.hex('gutter_fg')}; border-radius: 3px;"
            f" padding: 4px; }}"
            f"QListWidget::item:selected {{ background: {theme.hex('accent')}; color: white; }}")

    def set_font_size(self, size: int) -> None:
        self.list.setFont(code_font(size))
        self._restyle()

    def set_lines(self, lines: list[str]) -> None:
        self.list.clear()
        for line in lines:
            item = QListWidgetItem(line)
            item.setData(Qt.UserRole, line)
            self.list.addItem(item)

    def lines(self) -> list[str]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def code(self) -> str:
        return "\n".join(self.lines()) + "\n"

    def move(self, step: int) -> None:
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count() or not self.list.isEnabled():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self.changed.emit()

    def set_locked(self, locked: bool) -> None:
        for w in (self.list, self.up_btn, self.down_btn):
            w.setEnabled(not locked)


class QuizPanel(QScrollArea):
    """Multiple-choice questions; shows ✓/✗ and explanations after Check."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.questions = []
        self.groups: list[QButtonGroup] = []
        self.feedback: list[QLabel] = []
        self._size = 11
        self._build()
        theme.changed.connect(self._build_keep)

    def set_questions(self, questions) -> None:
        self.questions = list(questions)
        self._build()

    def set_font_size(self, size: int) -> None:
        self._size = size
        self._build_keep()

    def _build_keep(self) -> None:
        picks = self.picks()
        self._build()
        self.set_picks(picks)

    def _build(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        self.groups, self.feedback = [], []
        font_css = f"font-size: {self._size}pt;"
        for n, q in enumerate(self.questions, 1):
            title = QLabel(f"**Question {n}.** {q.question}")
            title.setTextFormat(Qt.MarkdownText)
            title.setWordWrap(True)
            title.setStyleSheet(font_css)
            layout.addWidget(title)
            group = QButtonGroup(page)
            for i, choice in enumerate(q.choices):
                btn = QRadioButton(choice)
                btn.setStyleSheet(font_css + " margin-left: 12px;")
                group.addButton(btn, i)
                layout.addWidget(btn)
            group.idClicked.connect(lambda _id, k=n - 1: self._picked(k))
            note = QLabel()
            note.setWordWrap(True)
            note.setTextFormat(Qt.MarkdownText)
            note.setStyleSheet(font_css + " margin-left: 12px;")
            note.hide()
            layout.addWidget(note)
            layout.addSpacing(14)
            self.groups.append(group)
            self.feedback.append(note)
        layout.addStretch(1)
        self.setWidget(page)

    def _picked(self, index: int) -> None:
        self.feedback[index].hide()          # changing an answer clears its old result
        self.changed.emit()

    def picks(self) -> list:
        return [g.checkedId() if g.checkedId() >= 0 else None for g in self.groups]

    def set_picks(self, picks: list) -> None:
        for group, pick in zip(self.groups, picks or []):
            if isinstance(pick, int) and group.button(pick) is not None:
                group.button(pick).setChecked(True)

    def clear(self) -> None:
        self._build()

    def show_results(self, results: list[bool]) -> None:
        good, bad = theme.hex("out_success"), theme.hex("out_fail")
        for q, ok, note, pick in zip(self.questions, results, self.feedback, self.picks()):
            if pick is None:
                text = f"<span style='color:{bad}'>Choose an answer.</span>"
            elif ok:
                text = f"<span style='color:{good}'>✓ Right!</span>"
            else:
                text = f"<span style='color:{bad}'>✗ Not quite, try another answer.</span>"
            if ok and q.explain:
                text += "  \n" + q.explain          # explain once it's right
            note.setTextFormat(Qt.RichText if not (ok and q.explain) else Qt.MarkdownText)
            note.setText(text)
            note.show()

    def set_locked(self, locked: bool) -> None:
        self.widget().setEnabled(not locked)


class PredictBox(QWidget):
    """Where the learner types the output they expect."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        label = QLabel("<b>What will this program print?</b> Type it exactly, one line per line. "
                       "Then click ✓ Check.")
        label.setWordWrap(True)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("Type the output here…")
        self.edit.textChanged.connect(self.changed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(label)
        layout.addWidget(self.edit)
        self.set_font_size(12)

    def set_font_size(self, size: int) -> None:
        self.edit.setFont(code_font(max(8, size - 1)))

    def text(self) -> str:
        return self.edit.toPlainText()

    def set_text(self, text: str) -> None:
        self.edit.setPlainText(text)

    def set_locked(self, locked: bool) -> None:
        self.edit.setReadOnly(locked)
