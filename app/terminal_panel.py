"""The terminal panel under the screens: Command Prompt, like the terminal in VS Code."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from .console_process import WINDOWS, ConsoleProcess

TITLE = "Command Prompt" if WINDOWS else "Terminal"
MISSING = ("The terminal needs two more packages. Close Python Tutor, run\r\n\r\n"
           "    pip install -r requirements.txt\r\n\r\nand start it again.\r\n")


class TerminalPanel(QWidget):
    close_requested = Signal()
    maximize_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process: ConsoleProcess | None = None
        self.view = None
        self._folder = None
        self._font_size = 11

        title = QLabel(f"⌨ {TITLE}")
        title.setStyleSheet("font-weight: bold;")
        header = QHBoxLayout()
        header.setContentsMargins(8, 2, 4, 2)
        header.addWidget(title)
        header.addStretch()

        def button(text, tip, slot):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(slot)
            header.addWidget(b)
            return b

        button("↻ Restart", "Stop everything and open a new Command Prompt", self.restart)
        button("🗑 Kill", "Stop everything and close the panel", self.kill)
        self.maximize_btn = button("▲ Maximize", "Make the terminal fill the window",
                                   lambda: self.maximize_toggled.emit(self.maximize_btn.isChecked()))
        self.maximize_btn.setCheckable(True)
        button("✕", "Hide the panel; the terminal keeps running (Ctrl+`)", self.close_requested.emit)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._layout.addLayout(header)
        self.setMinimumHeight(100)

    def show_maximized_state(self, maximized: bool) -> None:
        self.maximize_btn.setChecked(maximized)
        self.maximize_btn.setText("▼ Restore" if maximized else "▲ Maximize")
        self.maximize_btn.setToolTip("Back to the smaller panel" if maximized
                                     else "Make the terminal fill the window")

    def set_font_size(self, size: int) -> None:
        self._font_size = size
        if self.view is not None:
            self.view.set_font_size(size)

    def _make_view(self) -> bool:
        if self.view is not None:
            return True
        try:
            from .terminal_view import TerminalView

            if WINDOWS:
                import winpty  # noqa: F401
        except ImportError:
            message = QLabel(MISSING.replace("\r", ""))
            message.setContentsMargins(12, 8, 12, 8)
            message.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            message.setTextInteractionFlags(Qt.TextSelectableByMouse)
            if self._layout.count() == 1:
                self._layout.addWidget(message, 1)
            return False
        self.view = TerminalView()
        self.view.set_font_size(self._font_size)
        self.view.typed.connect(self._typed)
        self.view.size_changed.connect(self._resized)
        self._layout.addWidget(self.view, 1)
        return True

    def start(self, folder: Path | None = None) -> None:
        """Open Command Prompt, unless one is already running."""
        if not self._make_view() or self.process is not None:
            return
        self._folder = folder if folder and folder.is_dir() else Path.home()
        self.view.reset()
        columns, rows = self.view.grid_size()
        try:
            self.process = ConsoleProcess(str(self._folder), rows, columns)
        except Exception as e:                  # pywinpty raises its own error types
            self.view.feed(f"Could not start the terminal:\r\n{e}\r\n")
            return
        self.process.received.connect(self._received)
        self.process.exited.connect(self._exited)

    def focus_terminal(self) -> None:
        if self.view is not None:
            self.view.setFocus()

    def has_terminal_focus(self) -> bool:
        return self.view is not None and self.view.hasFocus()

    def restart(self) -> None:
        self.shutdown()
        self.start(self._folder)
        self.focus_terminal()

    def kill(self) -> None:
        self.shutdown()
        self.close_requested.emit()

    def shutdown(self) -> None:
        process, self.process = self.process, None
        if process is not None:
            process.close()

    def _received(self, text: str) -> None:
        if self.sender() is self.process:        # not late output from an old one
            self.view.feed(text)

    def _exited(self) -> None:                   # you typed `exit`
        if self.sender() is self.process:
            self.kill()

    def _typed(self, text: str) -> None:
        if self.process is not None:
            self.process.write(text)

    def _resized(self, rows: int, columns: int) -> None:
        if self.process is not None:
            self.process.resize(rows, columns)
