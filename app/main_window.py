"""Main window: switches between the Home, Lesson and Playground screens."""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox, QSplitter, QStackedWidget

import paths
import settings as app_settings
from course import Library
from course.packs import MY_LESSONS_ID, PackImportError, install, preview_import, remove_pack
from progress import ProgressStore

from completion import word_at

from .celebration import Celebration
from .editor import CodeEditor
from .home_screen import HomeScreen
from .lesson_screen import LessonScreen
from .packages_dialog import PackagesDialog
from .playground import PlaygroundScreen
from .reference_window import ReferenceWindow
from .settings_dialog import THEMES, SettingsDialog
from .terminal_panel import TerminalPanel
from .theme import theme

APP_NAME = "Python Tutor"
MAX_PROBLEMS_SHOWN = 15
PRACTICE_SIZE = 5          # lessons in one practice session


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1150, 760)

        self.progress = ProgressStore(paths.data_dir() / "progress.db")
        self.library = Library(paths.builtin_lessons_dir(), paths.packs_dir())
        self.library.reload()

        self.home = HomeScreen()
        self.lesson_screen = LessonScreen(self.library, self.progress)
        self.playground = PlaygroundScreen()

        self.stack = QStackedWidget()
        for screen in (self.home, self.lesson_screen, self.playground):
            self.stack.addWidget(screen)
        self.terminal = TerminalPanel()        # under every screen, hidden until asked for
        self.terminal.hide()
        self.terminal.close_requested.connect(self.hide_terminal)
        self.terminal.maximize_toggled.connect(self.maximize_terminal)
        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.addWidget(self.stack)
        self.splitter.addWidget(self.terminal)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setChildrenCollapsible(False)
        self.setCentralWidget(self.splitter)
        self._terminal_sized = False

        self.home.open_lesson.connect(self.open_lesson)
        self.home.open_playground.connect(self.show_playground)
        self.home.packages_requested.connect(self.show_packages)
        self.home.terminal_requested.connect(self.show_terminal)
        self.playground.terminal_requested.connect(self._terminal_button)
        self.home.practice_requested.connect(self.start_practice)
        self.home.import_requested.connect(self.import_lessons)
        self.home.remove_pack_requested.connect(self.remove_pack)
        self.lesson_screen.go_home.connect(self.show_home)
        self.lesson_screen.open_lesson.connect(self.open_lesson)
        self.lesson_screen.celebrate.connect(lambda t, m: self.celebration.celebrate(t, m))
        self.lesson_screen.practice_finished.connect(self._practice_finished)
        self.celebration = Celebration(self)
        self.reference = ReferenceWindow(self.library, self.progress, self)
        self.lesson_screen.reference_requested.connect(self.show_reference)
        self.playground.reference_requested.connect(self.show_reference)
        self.playground.go_home.connect(self.show_home)
        for panel in (self.lesson_screen.ai_panel, self.playground.ai_panel):
            panel.open_settings.connect(lambda: self.open_settings("ai"))

        self.settings = app_settings.load()
        theme.changed.connect(self._on_theme_changed)
        self._apply_settings()

        self._build_menus()
        self.show_home()

    # ----- settings ---------------------------------------------------

    def _apply_settings(self) -> None:
        s = self.settings.clamp()
        theme.apply(s.theme)
        self.lesson_screen.set_code_size(s.code_font_size)
        self.playground.workspace.set_font_size(s.code_font_size)
        for workspace in (self.lesson_screen.workspace, self.playground.workspace):
            for editor in workspace.editors():
                editor.set_completion_enabled(s.suggestions)
                editor.set_live_checks_enabled(s.live_checks)
                editor.hover_help_enabled = s.hover_help
        self.terminal.set_font_size(s.code_font_size)
        self.lesson_screen.set_text_size(s.text_font_size)
        if hasattr(self, "reference"):
            self.reference.set_text_size(s.text_font_size)
        self.lesson_screen.set_ai(s)
        self.playground.set_ai(s)
        self.playground.apply_file_types()

    def _settings_changed(self) -> None:
        self._apply_settings()
        app_settings.save(self.settings)

    def _on_theme_changed(self) -> None:
        self.home.apply_theme()
        self.home.refresh(self.library, self.progress)

    def _set_theme(self, value: str) -> None:
        self.settings.theme = value
        self._settings_changed()

    def open_settings(self, tab: str = "appearance") -> None:
        SettingsDialog(self.settings, self._settings_changed, self, tab=tab).exec()

    def _zoom(self, step: int) -> None:
        if step == 0:
            self.settings.code_font_size = app_settings.Settings().code_font_size
        else:
            self.settings.code_font_size += step
        self._settings_changed()
        self.statusBar().showMessage(f"Code size: {self.settings.code_font_size} pt", 2000)

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("&File")
        imp = QAction("&Import lessons…", self, shortcut=QKeySequence("Ctrl+I"))
        imp.triggered.connect(self.import_lessons)
        file_menu.addAction(imp)
        settings_act = QAction("&Settings…", self, shortcut=QKeySequence("Ctrl+,"))
        settings_act.triggered.connect(lambda: self.open_settings())
        file_menu.addAction(settings_act)
        file_menu.addSeparator()
        quit_act = QAction("E&xit", self)
        quit_act.triggered.connect(self.close)
        file_menu.addAction(quit_act)

        go_menu = self.menuBar().addMenu("&Go")
        home = QAction("&Home", self, shortcut=QKeySequence("Alt+Home"))
        home.triggered.connect(self.show_home)
        play = QAction("&Playground", self)
        play.triggered.connect(self.show_playground)
        go_menu.addAction(home)
        go_menu.addAction(play)
        packages_act = QAction("P&ackages…", self)
        packages_act.triggered.connect(self.show_packages)
        go_menu.addAction(packages_act)
        terminal_act = QAction("&Terminal", self, shortcut=QKeySequence("Ctrl+`"))
        terminal_act.triggered.connect(self.toggle_terminal)
        go_menu.addAction(terminal_act)

        view_menu = self.menuBar().addMenu("&View")
        zoom_in = QAction("Bigger code", self)
        zoom_in.setShortcuts([QKeySequence("Ctrl+="), QKeySequence("Ctrl++")])
        zoom_in.triggered.connect(lambda: self._zoom(+1))
        zoom_out = QAction("Smaller code", self, shortcut=QKeySequence("Ctrl+-"))
        zoom_out.triggered.connect(lambda: self._zoom(-1))
        zoom_reset = QAction("Normal code size", self, shortcut=QKeySequence("Ctrl+0"))
        zoom_reset.triggered.connect(lambda: self._zoom(0))
        for a in (zoom_in, zoom_out, zoom_reset):
            view_menu.addAction(a)
        view_menu.addSeparator()
        theme_menu = view_menu.addMenu("Theme")
        for label, value in THEMES:
            act = QAction(label, self)
            act.triggered.connect(lambda _=False, v=value: self._set_theme(v))
            theme_menu.addAction(act)

        help_menu = self.menuBar().addMenu("&Help")
        ref = QAction("📖 &Reference (cheat sheet)", self, shortcut=QKeySequence("F1"))
        ref.triggered.connect(self.show_reference)
        help_menu.addAction(ref)
        help_menu.addSeparator()
        guide = QAction("How to write lessons", self)
        guide.triggered.connect(self.open_lesson_guide)
        about = QAction(f"About {APP_NAME}", self)
        about.triggered.connect(lambda: QMessageBox.about(
            self, APP_NAME, f"<b>{APP_NAME}</b><br>Learn Python one small step at a time.<br>"
                            "Works fully offline."))
        help_menu.addAction(guide)
        help_menu.addAction(about)

    def show_reference(self, *_) -> None:
        """Open the cheat sheet; from the editor, jump to the word at the cursor."""
        query = ""
        editor = QApplication.focusWidget()
        if isinstance(editor, CodeEditor):
            word, _, _ = word_at(editor.toPlainText(), editor.textCursor().position())
            passed = self.progress.passed_keys()
            if len(word) > 1 and any(word.lower() in e.title.lower() and e.is_unlocked(passed)
                                     for e in self.reference.entries):
                query = word
        self.reference.show_reference(query)

    # ----- navigation -------------------------------------------------

    def show_home(self):
        self.maximize_terminal(False)
        self.lesson_screen.leave()
        self.home.refresh(self.library, self.progress)
        self.stack.setCurrentWidget(self.home)

    def show_playground(self):
        self.maximize_terminal(False)
        self.lesson_screen.leave()
        self.stack.setCurrentWidget(self.playground)
        self.playground.workspace.editor.setFocus()

    def show_packages(self) -> None:
        PackagesDialog(self).exec()

    # ----- terminal ---------------------------------------------------

    def show_terminal(self) -> None:
        first = not self._terminal_sized
        self.terminal.show()
        if first:
            height = self.splitter.height() or self.height()
            self.splitter.setSizes([height * 3 // 5, height * 2 // 5])
            self._terminal_sized = True
        self.terminal.start(self.playground.terminal_folder())
        self.terminal.focus_terminal()
        self.playground.set_terminal_shown(True)

    def hide_terminal(self) -> None:
        self.maximize_terminal(False)
        self.terminal.hide()
        self.playground.set_terminal_shown(False)
        if self.stack.currentWidget() is self.playground:
            self.playground.workspace.editor.setFocus()

    def toggle_terminal(self) -> None:
        """Ctrl+`, as in VS Code: show and go to the terminal; press again to hide it."""
        if self.terminal.isHidden():
            self.show_terminal()
        elif self.terminal.has_terminal_focus():
            self.hide_terminal()
        else:
            self.show_terminal()

    def _terminal_button(self) -> None:
        if self.terminal.isHidden():
            self.show_terminal()
        else:
            self.hide_terminal()

    def maximize_terminal(self, maximized: bool) -> None:
        self.stack.setVisible(not maximized)
        self.terminal.show_maximized_state(maximized)
        if maximized:
            self.terminal.focus_terminal()

    def open_lesson(self, key: str):
        lesson = self.library.find(key)
        if lesson is None:
            return
        self.maximize_terminal(False)
        self.progress.set_last_lesson(key)
        self.lesson_screen.show_lesson(lesson)
        self.stack.setCurrentWidget(self.lesson_screen)

    # ----- practice ---------------------------------------------------

    def start_practice(self):
        due = [k for k in self.progress.due_for_review() if self.library.find(k)]
        if not due:
            choice = QMessageBox.question(
                self, "Practice",
                "Nothing is due for practice today. Well done!\n\n"
                "Practise some lessons anyway? (The ones you practised longest ago come first.)")
            if choice != QMessageBox.Yes:
                return
            due = [k for k in self.progress.least_recently_practised() if self.library.find(k)]
        if self.lesson_screen.start_practice(due[:PRACTICE_SIZE]):
            self.maximize_terminal(False)
            self.stack.setCurrentWidget(self.lesson_screen)

    def _practice_finished(self, right: int, total: int):
        self.show_home()
        if right == total:
            title = "⭐ Perfect practice!"
        else:
            title = "🔁 Practice done"
        message = (f"{right} of {total} right first time. "
                   "Each lesson will come back for practice later, so it sticks.")
        streak = self.progress.streak()
        if streak >= 2:
            message += f"\n🔥 {streak}-day streak!"
        self.celebration.celebrate(title, message, pieces=140 if right == total else 40)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.celebration.isVisible():
            self.celebration.setGeometry(self.rect())

    def open_lesson_guide(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.docs_dir() / "writing_lessons.md")))

    # ----- importing and removing packs -------------------------------

    def import_lessons(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import lessons", "",
            "Lessons (*.pypack *.toml);;Lesson packs (*.pypack);;Single lesson (*.toml)")
        if not path:
            return
        try:
            preview = preview_import(Path(path), paths.packs_dir())
        except PackImportError as e:
            shown = e.problems[:MAX_PROBLEMS_SHOWN]
            more = len(e.problems) - len(shown)
            text = "\n".join("• " + p for p in shown)
            if more > 0:
                text += f"\n…and {more} more."
            box = QMessageBox(QMessageBox.Warning, "Can't import", f"{Path(path).name} can't be imported.",
                              QMessageBox.Ok, self)
            box.setInformativeText(text)
            if more > 0:
                box.setDetailedText("\n".join(e.problems))
            box.exec()
            return

        pack = preview.pack
        if preview.kind == "pack":
            units = len(pack.units)
            msg = (f"Import “{pack.name}” by {pack.author} (version {pack.version})?\n\n"
                   f"{len(pack.lessons)} lesson(s) in {units} unit(s).")
            if pack.description:
                msg += f"\n{pack.description}"
            if preview.installed_version:
                msg += (f"\n\nThis replaces the installed version {preview.installed_version}. "
                        "Your progress is kept.")
        else:
            lesson = pack.lessons[0]
            msg = f"Import the lesson “{lesson.title}” into “My lessons”?"
            if preview.installed_version:
                msg += "\n\nThis replaces a lesson with the same id."
        msg += ("\n\nLessons include test code that runs on this computer when you check "
                "an answer. Only import lessons from people you trust.")
        if QMessageBox.question(self, "Import lessons", msg) != QMessageBox.Yes:
            return

        try:
            install(preview, paths.packs_dir())
        except OSError as e:
            QMessageBox.warning(self, "Import lessons", f"Could not install the lessons:\n{e}")
            return
        self.library.reload()
        self.show_home()
        self.home.show_pack(pack.id if preview.kind == "pack" else MY_LESSONS_ID)   # open its tab
        self.statusBar().showMessage(f"Imported “{pack.name if preview.kind == 'pack' else pack.lessons[0].title}”.", 5000)

    def remove_pack(self, pack_id: str):
        pack = self.library.pack(pack_id)
        if pack is None or pack.builtin:
            return
        answer = QMessageBox.question(
            self, "Remove lesson pack",
            f"Remove “{pack.name}”?\n\nIf you import it again later, your progress will still be there.")
        if answer != QMessageBox.Yes:
            return
        try:
            remove_pack(pack_id, paths.packs_dir())
        except OSError as e:
            QMessageBox.warning(self, "Remove lesson pack", f"Could not remove the pack:\n{e}")
            return
        self.library.reload()
        self.show_home()

    # ----- closing ----------------------------------------------------

    def closeEvent(self, event):
        self.lesson_screen.leave()
        if not self.playground.confirm_discard():
            event.ignore()
            return
        self.playground.workspace.stop()
        self.terminal.shutdown()
        self.progress.close()
        event.accept()
