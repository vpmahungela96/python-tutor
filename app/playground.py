"""Playground: a small IDE with file tabs and a project panel, no exercise."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QFileDialog, QLabel, QMessageBox, QSizePolicy, QSplitter,
                               QTabBar, QToolBar, QVBoxLayout, QWidget)

from ai import TutorContext

from .ai_panel import AIPanel
from .project_panel import ProjectPanel
from .step_view import open_step_view
from .workspace import CodeWorkspace

STARTER_CODE = '''# Playground: write any Python code here and press F5 to run it.

name = input("What is your name? ")
print("Hello,", name + "!")

for n in range(1, 4):
    print("Counting:", n)
'''

MAX_FILE_BYTES = 1_000_000


def _inside(path: Path, other: Path) -> bool:
    return path == other or other in path.parents


class PlaygroundScreen(QWidget):
    go_home = Signal()
    reference_requested = Signal()
    terminal_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.file_label = QLabel()           # in the toolbar below
        self.file_label.setStyleSheet("padding-left: 12px; font-style: italic;")
        self.workspace = CodeWorkspace()
        self.workspace.running_changed.connect(self._update_actions)
        self.tabs = QTabBar()
        self.tabs.setTabsClosable(True)
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.ElideNone)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.workspace._editor_area.insertWidget(0, self.tabs)
        first = self.workspace.editor
        self._setup_tab(first, None)
        self.workspace.set_code(STARTER_CODE)

        self.project = ProjectPanel()
        self.project.file_requested.connect(self.open_path)
        self.project.path_renamed.connect(self._path_renamed)
        self.project.path_deleted.connect(self._path_deleted)
        self.project.hide()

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
        self.project_act = action("📁 Project", self._toggle_project, "Ctrl+B",
                                  "Show or hide the project's files (Ctrl+B)")
        self.project_act.setCheckable(True)
        toolbar.addAction(self.project_act)
        self.run_act = action("▶ Run", self.run, "F5", "Run your code (F5)")
        self.stop_act = action("■ Stop", self.workspace.stop, "Shift+F5", "Stop (Shift+F5)")
        self.step_act = action("👣 Step", self._step, "F10",
                               "Run the code one line at a time and watch the variables (F10)")
        toolbar.addAction(self.run_act)
        toolbar.addAction(self.stop_act)
        toolbar.addAction(self.step_act)
        toolbar.addAction(action("Clear output", self.workspace.output.clear))
        self.terminal_act = action("⌨ Terminal", self.terminal_requested.emit,
                                   tip="Show or hide Command Prompt below (Ctrl+`)")
        self.terminal_act.setCheckable(True)
        toolbar.addAction(self.terminal_act)
        toolbar.addAction(action("📖 Reference", lambda: self.reference_requested.emit(), None,
                                 "Cheat sheet of everything you've learned (F1)"))
        toolbar.addSeparator()
        toolbar.addAction(action("New", self.new_file, QKeySequence.New))
        toolbar.addAction(action("Open…", self.open_file, QKeySequence.Open))
        toolbar.addAction(action("Open folder…", self.open_folder, "Ctrl+Shift+O"))
        toolbar.addAction(action("Save", self.save_file, QKeySequence.Save))
        toolbar.addAction(action("Save As…", self.save_file_as, "Ctrl+Shift+S"))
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
        splitter.addWidget(self.project)
        splitter.addWidget(self.workspace)
        splitter.addWidget(self.ai_panel)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([220, 720, 380])
        close = QAction(self)
        close.setShortcut(QKeySequence("Ctrl+W"))
        close.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        close.triggered.connect(lambda: self.close_tab(self.tabs.currentIndex()))
        self.addAction(close)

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

    # ----- terminal ---------------------------------------------------

    def terminal_folder(self) -> Path | None:
        """Where a new terminal starts: the project folder, else the current file's."""
        if self.project.folder:
            return self.project.folder
        return self.current_file.parent if self.current_file else None

    def set_terminal_shown(self, shown: bool) -> None:
        self.terminal_act.setChecked(shown)

    # ----- running ----------------------------------------------------

    @staticmethod
    def _is_python(path: Path | None) -> bool:
        return path is None or path.suffix.lower() in (".py", ".pyw")

    def _save_all(self) -> bool:
        """Save every changed file that has a name, so imports see the latest code."""
        return all(self._write(e) for e in self.workspace.editors()
                   if e.file_path is not None and e.document().isModified())

    def run(self) -> None:
        if self.workspace.is_running():
            return
        path = self.current_file
        if not self._is_python(path):
            self.workspace.output.clear()
            self.workspace.output.write(
                f"{path.name} isn't a Python file. Open a .py file, then press Run.\n", "info")
        elif self._save_all():
            self.workspace.run(path)

    def _step(self) -> None:
        path = self.current_file
        if self.workspace.is_running() or not self._is_python(path) or not self._save_all():
            return
        open_step_view(self, self.workspace.code(), [], self.workspace.editor.font().pointSize(),
                       str(path.parent) if path else None)

    # ----- tabs -------------------------------------------------------

    @property
    def current_file(self) -> Path | None:
        return self.workspace.editor.file_path

    def _setup_tab(self, editor, path: Path | None) -> None:
        editor.file_path = path
        editor.document().modificationChanged.connect(self._update_file_label)
        index = self.tabs.addTab("")
        self.tabs.setTabData(index, editor)
        self.tabs.setCurrentIndex(index)
        self._update_titles()

    def _new_tab(self, path: Path | None, text: str = "") -> None:
        editor = self.workspace.add_editor()
        editor.setPlainText(text)
        editor.document().setModified(False)
        self._setup_tab(editor, path)
        self.apply_file_types()

    def _tab_changed(self, index: int) -> None:
        editor = self.tabs.tabData(index) if index >= 0 else None
        if editor is not None:
            self.workspace.show_file_editor(editor)
            self._update_file_label()
            editor.setFocus()

    def _index_of(self, editor) -> int:
        return next(i for i in range(self.tabs.count()) if self.tabs.tabData(i) is editor)

    def apply_file_types(self) -> None:
        """Only Python files get mistake underlines and suggestions."""
        for editor in self.workspace.editors():
            if not self._is_python(getattr(editor, "file_path", None)):
                editor.set_live_checks_enabled(False)
                editor.set_completion_enabled(False)

    def _update_titles(self) -> None:
        for i in range(self.tabs.count()):
            editor = self.tabs.tabData(i)
            if editor is None:
                continue
            path = editor.file_path
            star = " •" if editor.document().isModified() else ""
            self.tabs.setTabText(i, (path.name if path else "untitled.py") + star)
            self.tabs.setTabToolTip(i, str(path) if path else "Not saved yet")

    def _update_file_label(self, *_):
        self._update_titles()
        path = self.current_file
        self.file_label.setText(str(path.parent) if path else "Not saved yet")

    def close_tab(self, index: int, ask: bool = True) -> None:
        editor = self.tabs.tabData(index)
        if editor is None or (ask and not self._confirm_close(editor)):
            return
        if self.tabs.count() == 1:
            self._new_tab(None)
        self.tabs.removeTab(self._index_of(editor))
        self._tab_changed(self.tabs.currentIndex())
        self.workspace.remove_editor(editor)

    # ----- project ----------------------------------------------------

    def _toggle_project(self) -> None:
        show = self.project_act.isChecked()
        if show and self.project.folder is None and not self.open_folder():
            self.project_act.setChecked(False)
            return
        self.project.setVisible(show)

    def open_folder(self) -> bool:
        folder = QFileDialog.getExistingDirectory(self, "Open project folder")
        if not folder:
            return False
        self.project.set_folder(Path(folder))
        self.project.show()
        self.project_act.setChecked(True)
        return True

    def _path_renamed(self, old: Path, new: Path) -> None:
        for editor in self.workspace.editors():
            if editor.file_path and _inside(editor.file_path, old):
                editor.file_path = new / editor.file_path.relative_to(old)
        self._update_file_label()

    def _path_deleted(self, path: Path) -> None:
        for editor in self.workspace.editors():
            if editor.file_path and _inside(editor.file_path, path):
                if editor.document().isModified():     # keep the unsaved work
                    editor.file_path = None
                else:
                    self.close_tab(self._index_of(editor), ask=False)
        self._update_file_label()

    # ----- files ------------------------------------------------------

    def _confirm_close(self, editor) -> bool:
        if not editor.document().isModified():
            return True
        name = editor.file_path.name if editor.file_path else "untitled.py"
        self.tabs.setCurrentIndex(self._index_of(editor))
        answer = QMessageBox.question(
            self, "Playground", f"Save {name} first?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if answer == QMessageBox.Save:
            return self.save_file()
        return answer == QMessageBox.Discard

    def confirm_discard(self) -> bool:
        """Before closing the app: offer to save every changed file."""
        return all(self._confirm_close(e) for e in self.workspace.editors())

    def new_file(self):
        self._new_tab(None)

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open", str(self.project.folder or ""),
                                              "Python files (*.py);;All files (*)")
        if path:
            self.open_path(Path(path))

    def open_path(self, path: Path) -> None:
        """Show the file in its tab, opening one if needed."""
        for editor in self.workspace.editors():
            if editor.file_path == path:
                self.tabs.setCurrentIndex(self._index_of(editor))
                return
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise OSError("The file is too big for this editor.")
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            QMessageBox.warning(self, "Open", f"Could not open the file:\n{e}")
            return
        blank = self.workspace.editor
        replace = blank.file_path is None and not blank.toPlainText().strip()
        self._new_tab(path, text)
        if replace:                                    # don't leave an empty tab behind
            self.close_tab(self._index_of(blank), ask=False)

    def _write(self, editor) -> bool:
        try:
            editor.file_path.write_text(editor.toPlainText(), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "Save", f"Could not save the file:\n{e}")
            return False
        editor.document().setModified(False)
        return True

    def save_file(self) -> bool:
        if self.current_file is None:
            return self.save_file_as()
        return self._write(self.workspace.editor)

    def save_file_as(self) -> bool:
        start = str(self.project.folder / "my_program.py") if self.project.folder else "my_program.py"
        path, _ = QFileDialog.getSaveFileName(self, "Save As", start, "Python files (*.py)")
        if not path:
            return False
        self.workspace.editor.file_path = Path(path)
        self._update_file_label()
        return self.save_file()
