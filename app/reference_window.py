"""📖 Reference: a searchable cheat sheet of everything taught so far (F1)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QSplitter,
                               QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from course import Library
from course.reference import RefEntry, load_reference
from progress import ProgressStore

from .markdown_view import set_markdown
from .theme import theme


class ReferenceWindow(QDialog):
    def __init__(self, library: Library, progress: ProgressStore, parent=None):
        super().__init__(parent)
        self.setWindowTitle("📖 Reference")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowMinMaxButtonsHint, True)
        self.resize(900, 600)
        self.library, self.progress = library, progress
        try:
            self.entries = load_reference()
            problem = ""
        except (OSError, ValueError) as e:            # (tomllib errors are ValueErrors)
            self.entries, problem = [], f"The reference file could not be read: {e}"

        self.search = QLineEdit(placeholderText="Search, e.g. range, colon, dictionary…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.show_all = QCheckBox("Also show what I haven't learned yet")
        self.show_all.toggled.connect(self.refresh)
        self.counter = QLabel()

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(self._show_current)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)
        if problem:
            self.view.setPlainText(problem)

        split = QSplitter()
        split.addWidget(self.tree)
        split.addWidget(self.view)
        split.setSizes([280, 620])

        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.show_all)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(split, 1)
        layout.addWidget(self.counter)
        theme.changed.connect(self._show_current)

    def set_text_size(self, size: int) -> None:
        font = self.view.font()
        font.setPointSize(size)
        self.view.setFont(font)

    def show_reference(self, query: str = "") -> None:
        if query:
            self.search.setText(query)
        self.refresh()
        self.show()
        self.raise_()
        self.activateWindow()
        self.search.setFocus()
        self.search.selectAll()

    def _unlocked_by_title(self, entry: RefEntry) -> str:
        lesson = self.library.find(entry.unlocked_by)
        return f'"{lesson.title}"' if lesson else "a later lesson"

    def refresh(self, *_) -> None:
        passed = self.progress.passed_keys()
        current = self.tree.currentItem()
        keep = current.data(0, Qt.UserRole) if current else None
        query = self.search.text()
        self.tree.clear()
        sections: dict[str, QTreeWidgetItem] = {}
        unlocked_total = sum(e.is_unlocked(passed) for e in self.entries)
        first = select = None
        for entry in self.entries:
            unlocked = entry.is_unlocked(passed)
            if (not unlocked and not self.show_all.isChecked()) or not entry.matches(query):
                continue
            if entry.section not in sections:
                head = QTreeWidgetItem([entry.section])
                head.setFlags(Qt.ItemIsEnabled)
                font = head.font(0)
                font.setBold(True)
                head.setFont(0, font)
                self.tree.addTopLevelItem(head)
                sections[entry.section] = head
            item = QTreeWidgetItem([entry.title if unlocked else "🔒 " + entry.title])
            item.setData(0, Qt.UserRole, entry)
            if not unlocked:
                item.setForeground(0, theme.color("locked"))
            sections[entry.section].addChild(item)
            first = first or item
            if keep is not None and entry == keep:
                select = item
        self.tree.expandAll()
        shown = sum(s.childCount() for s in sections.values())
        locked_count = len(self.entries) - unlocked_total
        note = f"  ·  {locked_count} more unlock as you finish lessons" if locked_count else ""
        self.counter.setText(f"{unlocked_total} of {len(self.entries)} topics unlocked{note}"
                             + ("" if shown else "  ·  nothing matches your search"))
        self.tree.setCurrentItem(select or first)
        if not (select or first):
            self.view.clear()

    def _show_current(self, *_) -> None:
        item = self.tree.currentItem()
        entry = item.data(0, Qt.UserRole) if item else None
        if not isinstance(entry, RefEntry):
            return
        text = entry.markdown()
        if not entry.is_unlocked(self.progress.passed_keys()):
            text = f"*🔒 You'll learn this in {self._unlocked_by_title(entry)}.*\n\n" + text
        set_markdown(self.view, text, keep_scroll=False)
