"""Step-through view: run a program one line at a time and watch the variables."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QPlainTextEdit, QPushButton, QSlider, QSplitter, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from friendly_errors import ErrorInfo, explain, guide_text
from tracer import MAX_STEPS, Step, Trace, Tracer

from .editor import CodeEditor, code_font
from .theme import theme

PLAY_INTERVAL_MS = 800


def ask_for_inputs(parent, code: str, default_inputs: list[str]) -> list[str] | None:
    """If the program uses input(), ask what to type in advance. None = cancelled."""
    if "input(" not in code:
        return []
    text, ok = QInputDialog.getMultiLineText(
        parent, "Step through",
        "This program asks for input.\nType the answers it should get, one per line:",
        "\n".join(default_inputs))
    if not ok:
        return None
    return text.splitlines()


def open_step_view(parent, code: str, default_inputs: list[str] = (), font_size: int = 12,
                   folder: str | None = None) -> None:
    if not code.strip():
        return
    inputs = ask_for_inputs(parent, code, list(default_inputs))
    if inputs is None:
        return
    StepView(code, inputs, font_size, parent, folder).exec()


class StepView(QDialog):
    def __init__(self, code: str, inputs: list[str], font_size: int = 12, parent=None,
                 folder: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("Step through your code")
        self.resize(1100, 700)
        self.code = code
        self.trace: Trace | None = None
        self.index = 0

        self.info = QLabel("Tracing your program…")
        self.info.setWordWrap(True)
        self.info.setStyleSheet("font-size: 11pt; padding: 4px;")

        self.editor = CodeEditor()
        self.editor.set_font_size(font_size)
        self.editor.setPlainText(code)
        self.editor.setReadOnly(True)
        self.editor.show_current_line = False

        self.vars = QTreeWidget()
        self.vars.setHeaderLabels(["Variable", "Value", "Type"])
        self.vars.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.vars.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.vars.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.vars.setFont(code_font(max(8, font_size - 1)))
        self.vars.setRootIsDecorated(False)

        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(code_font(max(8, font_size - 1)))

        right = QSplitter(Qt.Vertical)
        right.addWidget(self._titled("Variables", self.vars))
        right.addWidget(self._titled("Output so far", self.output))
        right.setSizes([400, 220])
        body = QSplitter(Qt.Horizontal)
        body.addWidget(self._titled("Your code  <span style='font-weight:normal'>· "
                                    f"<span style='color:{theme.hex('accent')}'>■</span> runs next  · "
                                    f"<span style='color:{theme.hex('done')}'>■</span> just ran</span>",
                                    self.editor))
        body.addWidget(right)
        body.setSizes([560, 520])

        self.first_btn = QPushButton("⏮ Start")
        self.back_btn = QPushButton("◀ Back")
        self.next_btn = QPushButton("Next ▶")
        self.last_btn = QPushButton("End ⏭")
        self.play_btn = QPushButton("▶ Play")
        self.first_btn.clicked.connect(lambda: self.go(0))
        self.back_btn.clicked.connect(lambda: self.go(self.index - 1))
        self.next_btn.clicked.connect(lambda: self.go(self.index + 1))
        self.last_btn.clicked.connect(lambda: self.go(len(self.trace.steps) - 1))
        self.play_btn.clicked.connect(self.toggle_play)
        self.next_btn.setDefault(True)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.go)
        self.count = QLabel()
        close = QPushButton("Close")
        close.clicked.connect(self.accept)

        controls = QHBoxLayout()
        for w in (self.first_btn, self.back_btn, self.next_btn, self.last_btn, self.play_btn):
            controls.addWidget(w)
        controls.addWidget(self.slider, 1)
        controls.addWidget(self.count)
        controls.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(self.info)
        layout.addWidget(body, 1)
        layout.addLayout(controls)

        QShortcut(QKeySequence(Qt.Key_Right), self, lambda: self.go(self.index + 1))
        QShortcut(QKeySequence(Qt.Key_Left), self, lambda: self.go(self.index - 1))
        QShortcut(QKeySequence(Qt.Key_Space), self, self.toggle_play)

        self.timer = QTimer(self)
        self.timer.setInterval(PLAY_INTERVAL_MS)
        self.timer.timeout.connect(self._play_tick)
        self._set_controls(False)

        self.tracer = Tracer(self)
        self.tracer.traced.connect(self._traced)
        self.tracer.trace(code, inputs, folder)

    @staticmethod
    def _titled(title: str, widget: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel(f"<b>{title}</b>")
        layout.addWidget(label)
        layout.addWidget(widget)
        return box

    def _set_controls(self, enabled: bool) -> None:
        for w in (self.first_btn, self.back_btn, self.next_btn, self.last_btn, self.play_btn, self.slider):
            w.setEnabled(enabled)

    # ----- loading ----------------------------------------------------

    def _traced(self, trace: Trace) -> None:
        self.trace = trace
        if trace.failed or not trace.steps:
            message = trace.failed or "There's nothing to step through."
            if trace.error:
                message = self._error_text(trace.error)
                if trace.error.get("line"):
                    self.editor.mark_error_line(trace.error["line"])
            self.info.setText("⚠️ " + message)
            return
        self.slider.blockSignals(True)
        self.slider.setRange(0, len(trace.steps) - 1)
        self.slider.blockSignals(False)
        self._set_controls(True)
        self.go(0)

    def _error_text(self, error: dict) -> str:
        text = f"{error['type']}: {error['message']}"
        if error.get("line"):
            text += f" (line {error['line']})"
        tip = explain(error["type"], error["message"], self.code)
        return text + (f"\n💡 {tip}" if tip else "")

    # ----- moving through the steps ------------------------------------

    def go(self, index: int) -> None:
        if self.trace is None or not self.trace.steps:
            return
        index = max(0, min(index, len(self.trace.steps) - 1))
        self.index = index
        self.slider.blockSignals(True)
        self.slider.setValue(index)
        self.slider.blockSignals(False)
        step = self.trace.steps[index]
        previous = self.trace.steps[index - 1] if index > 0 else None
        last = index == len(self.trace.steps) - 1

        self.count.setText(f"Step {index + 1} of {len(self.trace.steps)}")
        self.back_btn.setEnabled(index > 0)
        self.first_btn.setEnabled(index > 0)
        self.next_btn.setEnabled(not last)
        self.last_btn.setEnabled(not last)
        if last and self.timer.isActive():
            self.toggle_play()

        self._show_lines(step, previous)
        self._show_vars(step, previous)
        output = self.trace.output[:step.out]
        error_at = -1
        if last and self.trace.error and self.trace.error.get("traceback"):
            # Python's own error message, then how to read it and what it means.
            error = self.trace.error
            info = ErrorInfo(error["type"], error["message"], error.get("line"))
            output += "\n"
            error_at = len(output)
            output += error["traceback"].rstrip("\n") + "\n\n" + guide_text(info, self.code, error["traceback"])
        self.output.setPlainText(output)
        bar = self.output.verticalScrollBar()
        bar.setValue(bar.maximum())
        if error_at >= 0:                      # start the view at Python's message
            cursor = self.output.textCursor()
            cursor.setPosition(error_at)
            self.output.setTextCursor(cursor)
            bar.setValue(bar.maximum())
            self.output.ensureCursorVisible()
        self.info.setText(self._describe(step, last))

    def _describe(self, step: Step, last: bool) -> str:
        where = step.stack[-1].name if step.stack else ""
        if step.event == "call":
            args = ", ".join(f"{k} = {v[0]}" for k, v in step.stack[-1].vars.items())
            text = f"📞 Calling {where[:-2]}({args})"
        elif step.event == "return":
            text = f"↩️ {where} is finished and gives back: {step.value}"
        elif step.event == "end":
            text = "✅ The program has finished. These are the final values."
        else:
            text = f"Line {step.line} runs next" + (f" (inside {where})" if where != "main program" else "") + "."
        if last and step.event != "end":
            t = self.trace
            if t.error:
                text += "\n❌ The program stopped here with an error: " + self._error_text(t.error)
            elif t.truncated:
                text += (f"\n⏸ Stopped after {MAX_STEPS} steps. That's a lot! "
                         "Is there an endless loop?")
            if t.needs_input:
                text += "\n⌨️ The program wanted more input than you typed in. Close this and try again."
        return text

    def _show_lines(self, step: Step, previous: Step | None) -> None:
        next_color = QColor(theme.color("accent"))
        next_color.setAlpha(110)
        done_color = QColor(theme.color("done"))
        done_color.setAlpha(60)
        marks = {}
        if previous is not None and previous.line:
            marks[previous.line] = done_color          # the line that just ran
        if step.line:
            marks[step.line] = next_color              # the line about to run
        error = self.trace.error if self.index == len(self.trace.steps) - 1 else None
        if error and error.get("line"):
            self.editor.mark_error_line(error["line"])
        else:
            self.editor.clear_error_line()
        self.editor.set_marked_lines(marks, show_line=step.line)

    def _show_vars(self, step: Step, previous: Step | None) -> None:
        before = {}
        if previous is not None:
            for frame in previous.stack:
                before[frame.name] = frame.vars
        self.vars.clear()
        changed_brush = QBrush(theme.color("out_success"))
        bold = QFont()
        bold.setBold(True)
        for depth, frame in enumerate(step.stack):
            header = QTreeWidgetItem([("   " * depth) + ("📄 " if depth == 0 else "📦 ") + frame.name, "", ""])
            header.setFirstColumnSpanned(True)
            header.setFont(0, bold)
            self.vars.addTopLevelItem(header)
            old = before.get(frame.name, {})
            if not frame.vars:
                empty = QTreeWidgetItem([("   " * depth) + "   (no variables yet)", "", ""])
                empty.setForeground(0, QBrush(theme.color("muted")))
                self.vars.addTopLevelItem(empty)
            for name, (value, type_name) in frame.vars.items():
                item = QTreeWidgetItem([("   " * depth) + "   " + name, value, type_name])
                is_new = name not in old
                if is_new or old.get(name, (None,))[0] != value:
                    for col in (0, 1):
                        item.setForeground(col, changed_brush)
                        item.setFont(col, bold)
                    item.setToolTip(1, "New" if is_new else f"Changed (was {old[name][0]})")
                self.vars.addTopLevelItem(item)

    # ----- play -------------------------------------------------------

    def toggle_play(self) -> None:
        if self.trace is None or not self.trace.steps:
            return
        if self.timer.isActive():
            self.timer.stop()
            self.play_btn.setText("▶ Play")
        else:
            if self.index >= len(self.trace.steps) - 1:
                self.go(0)
            self.timer.start()
            self.play_btn.setText("⏸ Pause")

    def _play_tick(self) -> None:
        self.go(self.index + 1)

    def done(self, result: int) -> None:
        self.timer.stop()
        self.tracer.stop()
        super().done(result)
