"""Output area: shows what the program prints, plus an input box for input()."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from .editor import code_font
from .theme import theme

# kinds of text: output, error, input, info, success (check passed),
# fail (check failed), explain (friendly error explanation)
BOLD_KINDS = {"success", "fail"}
MAX_LOG_CHARS = 200_000   # how much text is kept for re-colouring on theme change


class OutputPanel(QWidget):
    input_submitted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        title = QLabel("Output")
        title.setStyleSheet("font-weight: bold; padding: 2px;")

        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setFont(code_font(11))
        self.view.setMaximumBlockCount(5000)  # protects against endless printing

        self.input_box = QLineEdit()
        self.input_box.setFont(code_font(11))
        self.input_box.setPlaceholderText("Type input for your program here and press Enter")
        self.input_box.returnPressed.connect(self._submit)
        self.send_button = QPushButton("Send")
        self.send_button.clicked.connect(self._submit)

        input_row = QHBoxLayout()
        input_row.addWidget(self.input_box)
        input_row.addWidget(self.send_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(title)
        layout.addWidget(self.view)
        layout.addLayout(input_row)

        self.set_input_enabled(False)
        self._log: list[tuple[str, str]] = []
        self._log_chars = 0
        theme.changed.connect(self._recolor)

    def set_font_size(self, size: int) -> None:
        self.view.setFont(code_font(size))
        self.input_box.setFont(code_font(size))

    def write(self, text: str, kind: str = "output") -> None:
        self._insert(text, kind)
        self._log.append((text, kind))
        self._log_chars += len(text)
        while self._log_chars > MAX_LOG_CHARS and len(self._log) > 1:
            self._log_chars -= len(self._log.pop(0)[0])

    def _insert(self, text: str, kind: str) -> None:
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(theme.hex("out_" + kind)))
        if kind in ("info", "explain"):
            fmt.setFontItalic(kind == "info")
        if kind in BOLD_KINDS:
            fmt.setFontWeight(QFont.Bold)
        cursor = self.view.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(text, fmt)
        self.view.setTextCursor(cursor)
        self.view.ensureCursorVisible()

    def _recolor(self) -> None:
        """Redraw existing text in the new theme's colours."""
        self.view.clear()
        for text, kind in self._log:
            self._insert(text, kind)

    def show_from(self, text: str = "") -> None:
        """Scroll so the last place where `text` starts is at the top (no text: the very top)."""
        doc = self.view.toPlainText()
        index = doc.rfind(text) if text else 0
        if index < 0:
            return
        cursor = self.view.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.view.setTextCursor(cursor)
        self.view.ensureCursorVisible()           # scroll down first, so the target lands at the top
        cursor.setPosition(index)
        self.view.setTextCursor(cursor)
        self.view.ensureCursorVisible()

    def clear(self) -> None:
        self.view.clear()
        self._log, self._log_chars = [], 0

    def text(self) -> str:
        return self.view.toPlainText()

    def set_input_enabled(self, enabled: bool) -> None:
        self.input_box.setEnabled(enabled)
        self.send_button.setEnabled(enabled)
        if enabled:
            self.input_box.setFocus()
        else:
            self.input_box.clear()

    def _submit(self) -> None:
        text = self.input_box.text()
        self.input_box.clear()
        self.write(text + "\n", "input")  # echo it, like a real terminal
        self.input_submitted.emit(text)
