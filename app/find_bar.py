"""Find / Replace bar shown above the code editor (Ctrl+F, Ctrl+H)."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor, QTextDocument
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget


class FindBar(QWidget):
    def __init__(self, editor, parent=None):
        super().__init__(parent)
        self.editor = editor

        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("Find")
        self.find_edit.textChanged.connect(lambda _: self.find(from_start=True))
        self.find_edit.returnPressed.connect(self.find_next)
        self.replace_edit = QLineEdit()
        self.replace_edit.setPlaceholderText("Replace with")
        self.replace_edit.returnPressed.connect(self.replace_one)
        self.case_box = QCheckBox("Match case")
        self.status = QLabel()

        prev_btn = QPushButton("↑")
        prev_btn.setToolTip("Previous (Shift+Enter)")
        prev_btn.clicked.connect(self.find_previous)
        next_btn = QPushButton("↓")
        next_btn.setToolTip("Next (Enter)")
        next_btn.clicked.connect(self.find_next)
        for b in (prev_btn, next_btn):
            b.setFixedWidth(32)
        self.replace_btn = QPushButton("Replace")
        self.replace_btn.clicked.connect(self.replace_one)
        self.replace_all_btn = QPushButton("Replace all")
        self.replace_all_btn.clicked.connect(self.replace_all)
        close_btn = QPushButton("✕")
        close_btn.setFixedWidth(28)
        close_btn.setToolTip("Close (Esc)")
        close_btn.clicked.connect(self.close_bar)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.addWidget(self.find_edit, 2)
        layout.addWidget(prev_btn)
        layout.addWidget(next_btn)
        layout.addWidget(self.replace_edit, 2)
        layout.addWidget(self.replace_btn)
        layout.addWidget(self.replace_all_btn)
        layout.addWidget(self.case_box)
        layout.addWidget(self.status, 1)
        layout.addWidget(close_btn)

        QShortcut(QKeySequence("Shift+Return"), self.find_edit, self.find_previous,
                  context=Qt.WidgetShortcut)
        QShortcut(QKeySequence("Escape"), self, self.close_bar, context=Qt.WidgetWithChildrenShortcut)
        self.hide()

    def open_bar(self, replace: bool = False) -> None:
        if self.editor.isHidden():
            return
        if self.editor.isReadOnly():
            replace = False
        selected = self.editor.textCursor().selectedText()
        if selected and " " not in selected:        # one line selected: search for it
            self.find_edit.setText(selected)
        for w in (self.replace_edit, self.replace_btn, self.replace_all_btn):
            w.setVisible(replace)
        self.show()
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def close_bar(self) -> None:
        self.hide()
        self.editor.setFocus()

    def _flags(self, backward: bool = False):
        flags = QTextDocument.FindFlag(0)
        if self.case_box.isChecked():
            flags |= QTextDocument.FindCaseSensitively
        if backward:
            flags |= QTextDocument.FindBackward
        return flags

    def find(self, backward: bool = False, from_start: bool = False) -> bool:
        text = self.find_edit.text()
        if not text:
            self.status.clear()
            return False
        doc = self.editor.document()
        cursor = self.editor.textCursor()
        if from_start:
            cursor.setPosition(cursor.selectionStart())
        found = doc.find(text, cursor, self._flags(backward))
        if found.isNull():                               # wrap around
            start = QTextCursor(doc)
            if backward:
                start.movePosition(QTextCursor.End)
            found = doc.find(text, start, self._flags(backward))
        if found.isNull():
            self.status.setText("Not found")
            return False
        self.editor.setTextCursor(found)
        self.status.setText(f"{self.count()} found")
        return True

    def find_next(self) -> None:
        self.find()

    def find_previous(self) -> None:
        self.find(backward=True)

    def count(self) -> int:
        text = self.find_edit.text()
        doc = self.editor.document()
        n, cursor = 0, QTextCursor(doc)
        while True:
            cursor = doc.find(text, cursor, self._flags())
            if cursor.isNull():
                return n
            n += 1

    def _selection_matches(self) -> bool:
        selected = self.editor.textCursor().selectedText()
        target = self.find_edit.text()
        if self.case_box.isChecked():
            return selected == target
        return selected.lower() == target.lower()

    def replace_one(self) -> None:
        if self.editor.isReadOnly() or not self.find_edit.text():
            return
        if self._selection_matches():
            self.editor.textCursor().insertText(self.replace_edit.text())
        self.find()

    def replace_all(self) -> None:
        text = self.find_edit.text()
        if self.editor.isReadOnly() or not text:
            return
        doc = self.editor.document()
        edit = QTextCursor(doc)
        edit.beginEditBlock()                            # one Ctrl+Z undoes them all
        n, cursor = 0, QTextCursor(doc)
        while True:
            cursor = doc.find(text, cursor, self._flags())
            if cursor.isNull():
                break
            cursor.insertText(self.replace_edit.text())
            n += 1
        edit.endEditBlock()
        self.status.setText(f"Replaced {n}")
