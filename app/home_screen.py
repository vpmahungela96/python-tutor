"""Home screen: overall progress, Continue button, and the list of lessons."""

from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QFont
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QLabel, QMenu, QProgressBar,
                               QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from course import Library
from progress import ProgressStore

from .theme import theme

ROLE = Qt.UserRole  # stores ("pack", id) / ("lesson", key, unlocked)
KIND_ICONS = {"fix": "🐞", "predict": "🔮", "order": "🧩", "quiz": "❓"}


class HomeScreen(QWidget):
    open_lesson = Signal(str)            # lesson key
    open_playground = Signal()
    practice_requested = Signal()
    import_requested = Signal()
    remove_pack_requested = Signal(str)  # pack id

    def __init__(self, parent=None):
        super().__init__(parent)
        self._continue_key: str | None = None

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
        import_btn = QPushButton("Import lessons…")
        import_btn.setToolTip("Add a lesson pack (.pypack) or a single lesson (.toml)")
        import_btn.clicked.connect(self.import_requested)

        buttons = QHBoxLayout()
        buttons.addWidget(self.continue_btn)
        buttons.addWidget(self.practice_btn)
        buttons.addStretch()
        buttons.addWidget(playground_btn)
        buttons.addWidget(import_btn)

        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.hide()

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Lesson", "Status"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.setStyleSheet("QTreeWidget { font-size: 11pt; }")
        self.tree.itemDoubleClicked.connect(self._open_item)
        self.tree.itemActivated.connect(self._open_item)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)

        self.hint = QLabel("Double-click a lesson to open it. Lessons unlock one after another.")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.addWidget(title)
        layout.addWidget(self.subtitle)
        layout.addSpacing(10)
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
        passed = progress.passed_keys()
        helped = progress.helped_keys()
        total = library.total_lessons()
        done = sum(1 for p in library.packs for l in p.lessons if l.key in passed)
        self.progress_label.setText(f"{done} of {total} lessons completed")
        self.progress_bar.setMaximum(max(total, 1))
        self.progress_bar.setValue(done)

        target = library.continue_lesson(progress.last_lesson(), passed)
        self._continue_key = target.key if target else None
        self.continue_btn.setEnabled(target is not None)
        label = "Start" if done == 0 else "Continue"
        self.continue_btn.setText(f"{label}: {target.title}" if target else "Continue")

        # Streak, this week, practice.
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
        self.practice_btn.setVisible(done > 0)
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

        self.tree.clear()
        bold = QFont()
        bold.setBold(True)
        for pack in library.packs:
            n_done = sum(1 for l in pack.lessons if l.key in passed)
            pack_item = QTreeWidgetItem([pack.name, f"{n_done}/{len(pack.lessons)} done"])
            pack_item.setFont(0, bold)
            pack_item.setData(0, ROLE, ("pack", pack.id, pack.builtin))
            tip = f"{pack.name} — by {pack.author}, version {pack.version}"
            if pack.description:
                tip += f"\n{pack.description}"
            pack_item.setToolTip(0, tip)
            self.tree.addTopLevelItem(pack_item)

            for unit in pack.units:
                unit_item = QTreeWidgetItem(pack_item, [unit.name, ""])
                unit_item.setData(0, ROLE, ("unit",))
                for lesson in unit.lessons:
                    unlocked = library.is_unlocked(lesson, passed)
                    if lesson.key in helped:
                        status, color = "✓ Done (with help)", theme.color("muted")
                    elif lesson.key in passed:
                        status, color = "✓ Done", theme.color("done")
                    elif unlocked:
                        status, color = "Ready", None
                    else:
                        status, color = "🔒 Locked", theme.color("locked")
                    icon = KIND_ICONS.get(lesson.kind, "")
                    item = QTreeWidgetItem(unit_item, [f"{lesson.title}  {icon}".rstrip(), status])
                    if icon:
                        item.setToolTip(1, lesson.kind_label)
                    item.setData(0, ROLE, ("lesson", lesson.key, unlocked))
                    if color is not None:
                        for col in (0, 1):
                            item.setForeground(col, QBrush(color))
                    if not unlocked:
                        item.setToolTip(0, "Finish the lesson before this one to unlock it.")
                unit_done = all(l.key in passed for l in unit.lessons)
                unit_item.setText(1, "✓ Done" if unit_done else "")
                if unit_done:
                    unit_item.setForeground(1, QBrush(theme.color("done")))
                # Fold away finished units so the current one is easy to find.
                unit_item.setExpanded(not unit_done)
            pack_item.setExpanded(True)

    def _continue(self) -> None:
        if self._continue_key:
            self.open_lesson.emit(self._continue_key)

    def _open_item(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        data = item.data(0, ROLE)
        if data and data[0] == "lesson" and data[2]:
            self.open_lesson.emit(data[1])

    def _context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        data = item.data(0, ROLE) if item else None
        if not data or data[0] != "pack" or data[2]:
            return  # only imported packs can be removed
        menu = QMenu(self)
        remove = menu.addAction("Remove this lesson pack…")
        if menu.exec(self.tree.viewport().mapToGlobal(pos)) == remove:
            self.remove_pack_requested.emit(data[1])
