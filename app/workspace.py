"""Code editor + output panel + runner, shared by the Lesson and Playground screens."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from friendly_errors import parse_traceback, reading_guide
from runner import CodeRunner

from .editor import CodeEditor
from .find_bar import FindBar
from .output_panel import OutputPanel

RUN_TIME_LIMIT_S = 30


class CodeWorkspace(QWidget):
    running_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.editor = CodeEditor()
        self.output = OutputPanel()
        self.find_bar = FindBar(self.editor)

        editor_box = QWidget()
        box = QVBoxLayout(editor_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self.find_bar)
        box.addWidget(self.editor, 3)
        self._editor_area = box
        QShortcut(QKeySequence.Find, self, lambda: self.find_bar.open_bar(replace=False),
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence("Ctrl+H"), self, lambda: self.find_bar.open_bar(replace=True),
                  context=Qt.WidgetWithChildrenShortcut)

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(editor_box)
        splitter.addWidget(self.output)
        splitter.setSizes([440, 260])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)

        self.runner = CodeRunner(time_limit_s=RUN_TIME_LIMIT_S, parent=self)
        self.runner.started.connect(self._on_started)
        self.runner.output.connect(lambda t: self.output.write(t, "output"))
        self.runner.error.connect(self._on_error_text)
        self.runner.finished.connect(self._on_finished)
        self.output.input_submitted.connect(self.runner.send_input)
        self._stderr: list[str] = []
        self.read_only = False
        self._locked = False

    def add_panel(self, widget: QWidget, stretch: int = 2) -> None:
        """Put an extra panel (e.g. the prediction box) under or instead of the editor."""
        self._editor_area.addWidget(widget, stretch)

    def show_editor(self, visible: bool) -> None:
        self.editor.setVisible(visible)
        if not visible:
            self.find_bar.hide()

    def set_font_size(self, size: int) -> None:
        self.editor.set_font_size(size)
        self.output.set_font_size(max(8, size - 1))

    # ----- code -------------------------------------------------------

    def code(self) -> str:
        return self.editor.toPlainText()

    def set_code(self, code: str) -> None:
        """Load code fresh (a new lesson or file): no undo history."""
        self.editor.setPlainText(code)
        self.editor.document().setModified(False)

    def replace_code(self, code: str) -> None:
        """Swap in different code in a way Ctrl+Z can undo."""
        self.editor.replace_all_text(code)

    def set_locked(self, locked: bool) -> None:
        """Lock the editor while code is running or being checked."""
        self._locked = locked
        self.editor.setReadOnly(locked or self.read_only)

    def set_read_only(self, read_only: bool) -> None:
        """Keep the code fixed (e.g. a program to read in a predict exercise)."""
        self.read_only = read_only
        self.editor.setReadOnly(read_only or self._locked)

    # ----- running ----------------------------------------------------

    def is_running(self) -> bool:
        return self.runner.is_running()

    def run(self) -> None:
        if self.is_running():
            return
        self.output.clear()
        self.editor.clear_error_line()
        self._stderr = []
        self.runner.run(self.code())

    def _on_error_text(self, text: str) -> None:
        self._stderr.append(text)
        self.output.write(text, "error")

    def stop(self) -> None:
        self.runner.stop()

    def _on_started(self) -> None:
        self.output.set_input_enabled(True)
        self.set_locked(True)
        self.running_changed.emit(True)

    def _on_finished(self, exit_code: int, reason: str) -> None:
        self.output.set_input_enabled(False)
        self.set_locked(False)
        messages = {
            "stopped": "Program stopped.",
            "timeout": f"Program stopped: it ran longer than {RUN_TIME_LIMIT_S} seconds "
                       "(maybe an endless loop?).",
            "failed": "Could not run the program.",
        }
        if reason in messages:
            self.output.write("\n" + messages[reason] + "\n", "info")
        elif exit_code == 0:
            self.output.write("\n— Program finished —\n", "info")
        else:
            self.output.write("\n— Program ended with an error —\n", "info")
            self.show_error_help("".join(self._stderr))
        self.running_changed.emit(False)

    def show_error_help(self, traceback_text: str) -> None:
        """Under Python's error message: how to read it, what it means, and highlight its line."""
        info = parse_traceback(traceback_text)
        if info is None:
            return
        for text, kind in reading_guide(info, self.code(), traceback_text):
            self.output.write(text, kind)
        # Start the view at Python's own message, not at the end of the explanation.
        first_line = traceback_text.strip().splitlines()[0]
        self.output.show_from(first_line)
        if info.line:
            self.editor.mark_error_line(info.line)
