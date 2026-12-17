"""The suggestion list that appears under the cursor while typing."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHeaderView, QLabel, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from completion import Suggestion

from .highlighter import CONTROL, _name_kind
from .theme import theme


def _kind_colour(s: Suggestion) -> str:
    """The syntax colour the suggested name would have in the editor."""
    if s.kind == "keyword":
        return "control" if s.text in CONTROL else "keyword"
    if s.kind == "module":
        return "class"
    if s.kind in ("function", "method"):
        return "function"
    if s.kind == "built-in":
        return _name_kind(s.text, 0, len(s.text), s.text)
    return "variable"

VISIBLE_ROWS = 8
WIDTH = 360


class CompletionPopup(QFrame):
    """A child of the editor, so the keyboard focus stays in the code."""
    chosen = Signal()             # clicked with the mouse

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.items: list[Suggestion] = []
        self.setFrameShape(QFrame.Box)
        self.setFocusPolicy(Qt.NoFocus)

        self.list = QTreeWidget()
        self.list.setColumnCount(2)
        self.list.setHeaderHidden(True)
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.list.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.list.currentItemChanged.connect(lambda *_: self._show_detail())
        self.list.itemClicked.connect(lambda *_: self.chosen.emit())

        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setContentsMargins(6, 3, 6, 4)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        layout.addWidget(self.list)
        layout.addWidget(self.detail)
        theme.changed.connect(self._restyle)
        self._restyle()
        self.hide()

    def _restyle(self) -> None:
        c = theme.hex
        self.setStyleSheet(
            f"CompletionPopup {{ background: {c('editor_bg')}; border: 1px solid {c('accent')}; }}"
            f"QTreeWidget {{ background: {c('editor_bg')}; color: {c('editor_fg')}; border: none; }}"
            f"QTreeWidget::item:selected {{ background: {c('accent')}; color: white; }}"
            f"QLabel {{ color: {c('muted')}; background: {c('editor_bg')};"
            f" border-top: 1px solid {c('gutter_fg')}; }}")

    def show_items(self, items: list[Suggestion]) -> None:
        self.items = items
        self.list.clear()
        font = self.editor.font()
        small = self.editor.font()
        small.setPointSize(max(7, font.pointSize() - 2))
        self.detail.setFont(small)
        muted = QBrush(theme.color("muted"))
        for s in items:
            item = QTreeWidgetItem([s.text + ("()" if s.call else ""), s.kind])
            item.setFont(0, font)
            item.setFont(1, small)
            item.setForeground(1, muted)
            item.setForeground(0, QBrush(theme.color(_kind_colour(s))))
            self.list.addTopLevelItem(item)
        self.list.setCurrentItem(self.list.topLevelItem(0))
        self._place()
        self.show()
        self.raise_()

    def _place(self) -> None:
        editor = self.editor
        row = self.list.sizeHintForRow(0) if self.items else 20
        rows = min(len(self.items), VISIBLE_ROWS)
        width = min(WIDTH, max(200, editor.width() - 20))
        list_h = rows * row + 2 * self.list.frameWidth() + 2
        self.list.setFixedHeight(list_h)
        detail_h = self.detail.heightForWidth(width - 2) if self.detail.text() else 0
        height = list_h + max(0, detail_h) + 2
        rect = editor.cursorRect()
        below = editor.viewport().mapTo(editor, rect.bottomLeft())
        above = editor.viewport().mapTo(editor, rect.topLeft())
        x = max(0, min(below.x(), editor.width() - width - 4))
        y = below.y() + 2
        if y + height > editor.height() and above.y() - height > 0:
            y = above.y() - height - 2          # no room below: open upwards
        self.setGeometry(x, y, width, height)

    def _show_detail(self) -> None:
        s = self.current()
        self.detail.setText(s.detail if s else "")
        self.detail.setVisible(bool(s and s.detail))
        if self.isVisible():
            self._place()

    def current(self) -> Suggestion | None:
        row = self.list.indexOfTopLevelItem(self.list.currentItem())
        return self.items[row] if 0 <= row < len(self.items) else None

    def move_selection(self, step: int) -> None:
        if not self.items:
            return
        row = self.list.indexOfTopLevelItem(self.list.currentItem())
        row = max(0, min(len(self.items) - 1, row + step))
        self.list.setCurrentItem(self.list.topLevelItem(row))
