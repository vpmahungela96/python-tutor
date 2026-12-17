"""Playground: a free coding space with Open/Save, no exercise."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QFileDialog, QLabel, QMessageBox, QSizePolicy, QSplitter,
                               QToolBar, QVBoxLayout, QWidget)

from ai import TutorContext

from .ai_panel import AIPanel
from .step_view import open_step_view
from .workspace import CodeWorkspace

STARTER_CODE = '''# Playground: write any Python code here and press F5 to run it.

name = input("What is your name? ")
print("Hello,", name + "!")

for n in range(1, 4):
    print("Counting:", n)
'''


class PlaygroundScreen(QWidget):
    go_home = Signal()
    reference_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_file: Path | None = None
        self.workspace = CodeWorkspace()
        self.workspace.set_code(STARTER_CODE)
        self.workspace.running_changed.connect(self._update_actions)
        doc = self.workspace.editor.document()
        doc.modificationChanged.connect(self._update_file_label)

        toolbar = QToolBar()
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonTextOnly)

        def action(text, slot, shortcut=None, tip=None):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            if tip:
                a.setToolTip(tip)
            a.triggered.connect(slot)
            return a

        toolbar.addAction(action("← Home", self.go_home))
        toolbar.addSeparator()
        self.run_act = action("▶ Run", self.workspace.run, "F5", "Run your code (F5)")
        self.stop_act = action("■ Stop", self.workspace.stop, "Shift+F5", "Stop (Shift+F5)")
        self.step_act = action("👣 Step", self._step, "F10",
                               "Run the code one line at a time and watch the variables (F10)")
        toolbar.addAction(self.run_act)
        toolbar.addAction(self.stop_act)
        toolbar.addAction(self.step_act)
        toolbar.addAction(action("Clear output", self.workspace.output.clear))
        toolbar.addAction(action("📖 Reference", lambda: self.reference_requested.emit(), None,
                                 "Cheat sheet of everything you've learned (F1)"))
        toolbar.addSeparator()
        toolbar.addAction(action("New", self.new_file, QKeySequence.New))
        toolbar.addAction(action("Open…", self.open_file, QKeySequence.Open))
        toolbar.addAction(action("Save", self.save_file, QKeySequence.Save))
        toolbar.addAction(action("Save As…", self.save_file_as, "Ctrl+Shift+S"))
        self.file_label = QLabel()
        self.file_label.setStyleSheet("padding-left: 12px; font-style: italic;")
        toolbar.addWidget(self.file_label)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        toolbar.addWidget(spacer)
        self.ai_act = action("🤖 Ask AI", self.toggle_ai, tip="Show or hide the AI helper")
        self.ai_act.setCheckable(True)
        self.ai_act.setVisible(False)
        toolbar.addAction(self.ai_act)

        self.ai_panel = AIPanel(self._tutor_context)
        self.ai_panel.hide()
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.workspace)
        splitter.addWidget(self.ai_panel)
        splitter.setSizes([720, 380])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(toolbar)
        layout.addWidget(splitter)

        self._update_actions(False)
        self._update_file_label()

    # ----- AI helper --------------------------------------------------

    def set_ai(self, settings) -> None:
        self.ai_panel.set_settings(settings)
        self.ai_act.setVisible(settings.ai_enabled)
        if not settings.ai_enabled:
            self.ai_act.setChecked(False)
            self.ai_panel.hide()

    def toggle_ai(self) -> None:
        self.ai_panel.setVisible(self.ai_act.isChecked())
        if self.ai_act.isChecked():
            self.ai_panel.input.setFocus()

    def show_ai(self) -> None:
        self.ai_act.setChecked(True)
        self.toggle_ai()

    def _tutor_context(self) -> TutorContext:
        return TutorContext(mode="playground", code=self.workspace.code(),
                            output=self.workspace.output.text())

    def _update_actions(self, running: bool) -> None:
        self.run_act.setEnabled(not running)
        self.stop_act.setEnabled(running)
        self.step_act.setEnabled(not running)

    def _step(self) -> None:
        if not self.workspace.is_running():
            open_step_view(self, self.workspace.code(), [], self.workspace.editor.font().pointSize())

    def _update_file_label(self, *_):
        name = self.current_file.name if self.current_file else "untitled.py"
        star = " *" if self.workspace.editor.document().isModified() else ""
        self.file_label.setText(name + star)

    # ----- files ------------------------------------------------------

    def confirm_discard(self) -> bool:
        if not self.workspace.editor.document().isModified():
            return True
        answer = QMessageBox.question(
            self, "Playground", "Save your Playground code first?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if answer == QMessageBox.Save:
            return self.save_file()
        return answer == QMessageBox.Discard

    def new_file(self):
        if self.confirm_discard():
            self.workspace.set_code("")
            self.current_file = None
            self._update_file_label()

    def open_file(self):
        if not self.confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open", "", "Python files (*.py);;All files (*)")
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            QMessageBox.warning(self, "Open", f"Could not open the file:\n{e}")
            return
        self.workspace.set_code(text)
        self.current_file = Path(path)
        self._update_file_label()

    def save_file(self) -> bool:
        if self.current_file is None:
            return self.save_file_as()
        try:
            self.current_file.write_text(self.workspace.code(), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "Save", f"Could not save the file:\n{e}")
            return False
        self.workspace.editor.document().setModified(False)
        return True

    def save_file_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(self, "Save As", "my_program.py", "Python files (*.py)")
        if not path:
            return False
        self.current_file = Path(path)
        self._update_file_label()
        return self.save_file()
