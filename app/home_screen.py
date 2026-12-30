"""Home screen: one tab per lesson pack, with its progress, Continue button and lessons."""

from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QFont
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QLabel, QMenu, QProgressBar,
                               QPushButton, QTabBar, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from course import Library
from progress import ProgressStore

from .theme import theme

ROLE = Qt.UserRole  # stores ("unit",) / ("lesson", key)
KIND_ICONS = {"fix": "🐞", "predict": "🔮", "order": "🧩", "quiz": "❓"}


class HomeScreen(QWidget):
    open_lesson = Signal(str)            # lesson key
    open_playground = Signal()
    packages_requested = Signal()
    terminal_requested = Signal()
    practice_requested = Signal()
    import_requested = Signal()
    remove_pack_requested = Signal(str)  # pack id

    def __init__(self, parent=None):
        super().__init__(parent)
        self._continue_key: str | None = None
        self._library: Library | None = None
        self._progress: ProgressStore | None = None
        self._pack_id: str | None = None    # the pack whose tab is showing

        title = QLabel("Python Tutor")
        title.setStyleSheet("font-size: 24pt; font-weight: bold;")
        self.subtitle = QLabel("Learn Python one small step at a time.")

        self.progress_label = QLabel()
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(10)

        self.stats_label = QLabel()

        self.continue_btn = QPushButton("Continue")
        self.continue_btn.clicked.connect(self._continue)
        self.practice_btn = QPushButton("🔁 Practice")
        self.practice_btn.clicked.connect(self.practice_requested)
        playground_btn = QPushButton("Playground")
        playground_btn.setToolTip("Write and run any Python code freely")
        playground_btn.clicked.connect(self.open_playground)
        packages_btn = QPushButton("📦 Packages")
        packages_btn.setToolTip("Search for and install Python packages")
        packages_btn.clicked.connect(self.packages_requested)
        terminal_btn = QPushButton("⌨ Terminal")
        terminal_btn.setToolTip("Open Command Prompt at the bottom of the window (Ctrl+`)")
        terminal_btn.clicked.connect(self.terminal_requested)
        import_btn = QPushButton("Import lessons…")
        import_btn.setToolTip("Add a lesson pack (.pypack) or a single lesson (.toml)")
        import_btn.clicked.connect(self.import_requested)

        buttons = QHBoxLayout()
        buttons.addWidget(self.continue_btn)
        buttons.addWidget(self.practice_btn)
        buttons.addStretch()
        buttons.addWidget(playground_btn)
        buttons.addWidget(packages_btn)
        buttons.addWidget(terminal_btn)
        buttons.addWidget(import_btn)

        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.hide()

        # One tab per lesson pack: the built-in course, other built-in plans, then imports.
        self.tabs = QTabBar()
        self.tabs.setDocumentMode(True)
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(True)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._tab_menu)
        self.pack_info = QLabel()
        self.pack_info.setWordWrap(True)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Lesson", "Status"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.setStyleSheet("QTreeWidget { font-size: 11pt; }")
        self.tree.itemDoubleClicked.connect(self._open_item)
        self.tree.itemActivated.connect(self._open_item)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)

        self.hint = QLabel("Double-click a lesson to open it. You can do the lessons in any order.")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.addWidget(title)
        layout.addWidget(self.subtitle)
        layout.addSpacing(8)
        layout.addWidget(self.tabs)
        layout.addWidget(self.pack_info)
        layout.addSpacing(4)
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.stats_label)
        layout.addSpacing(6)
        layout.addLayout(buttons)
        layout.addWidget(self.warning)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.hint)
        self.apply_theme()

    def apply_theme(self) -> None:
        c = theme.hex
        self.subtitle.setStyleSheet(f"font-size: 11pt; color: {c('muted')};")
        self.stats_label.setStyleSheet("font-size: 10pt; padding-top: 4px;")
        self.hint.setStyleSheet(f"color: {c('muted')};")
        self.pack_info.setStyleSheet(f"color: {c('muted')}; padding-top: 6px;")
        self.tabs.setStyleSheet("QTabBar { font-size: 11pt; } QTabBar::tab { padding: 6px 14px; }")
        self.warning.setStyleSheet(f"color: {c('warning_fg')}; background: {c('warning_bg')}; padding: 6px;")
        self.progress_bar.setStyleSheet(
            f"QProgressBar {{ border: 1px solid {c('progress_border')}; border-radius: 5px;"
            f" background: {c('progress_bg')}; }}"
            f"QProgressBar::chunk {{ background: {c('done')}; border-radius: 4px; }}")
        self.continue_btn.setStyleSheet(
            f"QPushButton {{ background: {c('accent')}; color: white; font-size: 11pt;"
            " padding: 8px 18px; border-radius: 4px; }"
            f"QPushButton:hover {{ background: {c('accent_hover')}; }}"
            "QPushButton:disabled { background: #888; }")

    def refresh(self, library: Library, progress: ProgressStore) -> None:
        self._library, self._progress = library, progress
        passed = progress.passed_keys()

        # Streak, this week, practice: these count every pack.
        done_any = any(l.key in passed for p in library.packs for l in p.lessons)
        streak = progress.streak()
        week = progress.lessons_completed_since(date.today() - timedelta(days=6))
        due = [k for k in progress.due_for_review() if library.find(k) is not None]
        parts = []
        if streak:
            parts.append(f"🔥 {streak}-day streak" + ("" if progress.solved_today() else
                                                       " (solve something today to keep it)"))
        if week:
            parts.append(f"✓ {week} lesson{'s' if week != 1 else ''} completed this week")
        self.stats_label.setText("   ·   ".join(parts))
        self.stats_label.setVisible(bool(parts))
        self.practice_btn.setVisible(done_any)
        self.practice_btn.setText(f"🔁 Practice ({len(due)} due)" if due else "🔁 Practice")
        self.practice_btn.setToolTip(
            "Solve finished lessons again, with new values where possible. Lessons come back "
            "after 1, 3, 7, 14 and 30 days, which helps you remember them."
            if due else "Nothing is due today, but you can still practise.")

        if library.errors:
            self.warning.setText("\n\n".join(library.errors))
            self.warning.show()
        else:
            self.warning.hide()

        # Keep the tab that was showing; otherwise open the pack of the last lesson.
        ids = [p.id for p in library.packs]
        if self._pack_id not in ids:
            last = library.find(progress.last_lesson())
            self._pack_id = last.pack_id if last is not None else (ids[0] if ids else None)
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for pack in library.packs:
            i = self.tabs.addTab(pack.name)
            self.tabs.setTabData(i, pack.id)
            tip = f"{pack.name} — by {pack.author}, version {pack.version}"
            if pack.description:
                tip += f"\n{pack.description}"
            self.tabs.setTabToolTip(i, tip)
        if self._pack_id in ids:
            self.tabs.setCurrentIndex(ids.index(self._pack_id))
        self.tabs.blockSignals(False)
        self.tabs.setVisible(len(ids) > 1)
        self._show_pack()

    def _tab_changed(self, index: int) -> None:
        self._pack_id = self.tabs.tabData(index) if index >= 0 else None
        self._show_pack()

    def show_pack(self, pack_id: str) -> None:
        """Switch to a pack's tab (after importing it, for example)."""
        self._pack_id = pack_id
        if self._library is not None and self._progress is not None:
            self.refresh(self._library, self._progress)

    def _show_pack(self) -> None:
        library, progress = self._library, self._progress
        pack = library.pack(self._pack_id) if library and self._pack_id else None
        self.tree.clear()
        if pack is None or progress is None:
            self.pack_info.clear()
            self.progress_label.setText("No lessons yet.")
            self.continue_btn.setEnabled(False)
            return
        passed = progress.passed_keys()
        helped = progress.helped_keys()
        total = len(pack.lessons)
        done = sum(1 for l in pack.lessons if l.key in passed)
        self.pack_info.setText(pack.description)
        self.pack_info.setVisible(bool(pack.description))
        self.progress_label.setText(f"{done} of {total} lessons completed")
        self.progress_bar.setMaximum(max(total, 1))
        self.progress_bar.setValue(done)

        # Continue: the first unfinished lesson in this pack.
        target = next((l for l in pack.lessons if l.key not in passed), None)
        self._continue_key = target.key if target else None
        self.continue_btn.setEnabled(target is not None)
        label = "Start" if done == 0 else "Continue"
        self.continue_btn.setText(f"{label}: {target.title}" if target else "✓ All done")

        for unit in pack.units:
            unit_item = QTreeWidgetItem([unit.name, ""])
            unit_item.setData(0, ROLE, ("unit",))
            bold = QFont()
            bold.setBold(True)
            unit_item.setFont(0, bold)
            self.tree.addTopLevelItem(unit_item)
            for lesson in unit.lessons:
                if lesson.key in helped:
                    status, color = "✓ Done (with help)", theme.color("muted")
                elif lesson.key in passed:
                    status, color = "✓ Done", theme.color("done")
                else:
                    status, color = "Ready", None
                icon = KIND_ICONS.get(lesson.kind, "")
                item = QTreeWidgetItem(unit_item, [f"{lesson.title}  {icon}".rstrip(), status])
                if icon:
                    item.setToolTip(1, lesson.kind_label)
                item.setData(0, ROLE, ("lesson", lesson.key))
                if color is not None:
                    for col in (0, 1):
                        item.setForeground(col, QBrush(color))
            unit_done = all(l.key in passed for l in unit.lessons)
            unit_item.setText(1, "✓ Done" if unit_done else "")
            if unit_done:
                unit_item.setForeground(1, QBrush(theme.color("done")))
            # Fold away finished units so the current one is easy to find.
            unit_item.setExpanded(not unit_done)

    def _continue(self) -> None:
        if self._continue_key:
            self.open_lesson.emit(self._continue_key)

    def _open_item(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        data = item.data(0, ROLE)
        if data and data[0] == "lesson":
            self.open_lesson.emit(data[1])

    def _offer_remove(self, global_pos) -> None:
        pack = self._library.pack(self._pack_id) if self._library and self._pack_id else None
        if pack is None or pack.builtin:
            return  # only imported packs can be removed
        menu = QMenu(self)
        remove = menu.addAction(f"Remove the lesson pack “{pack.name}”…")
        if menu.exec(global_pos) == remove:
            self.remove_pack_requested.emit(pack.id)

    def _context_menu(self, pos) -> None:
        self._offer_remove(self.tree.viewport().mapToGlobal(pos))

    def _tab_menu(self, pos) -> None:
        index = self.tabs.tabAt(pos)
        if index < 0:
            return
        self.tabs.setCurrentIndex(index)
        self._offer_remove(self.tabs.mapToGlobal(pos))
