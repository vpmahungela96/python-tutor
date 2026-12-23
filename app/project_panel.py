"""The project panel: the files in one folder, with new, rename and delete."""

from pathlib import Path

from PySide6.QtCore import QDir, QFile, Qt, Signal
from PySide6.QtWidgets import (QFileSystemModel, QHBoxLayout, QInputDialog, QLabel, QMenu,
                               QMessageBox, QPushButton, QTreeView, QVBoxLayout, QWidget)


class ProjectPanel(QWidget):
    file_requested = Signal(object)          # Path to open
    path_renamed = Signal(object, object)    # old Path, new Path
    path_deleted = Signal(object)            # Path

    def __init__(self, parent=None):
        super().__init__(parent)
        self.folder: Path | None = None
        self.title = QLabel("No folder open")
        self.title.setStyleSheet("font-weight: bold; padding: 4px;")

        buttons = QHBoxLayout()
        for text, slot in (("+ File", self.new_file), ("+ Folder", self.new_folder)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, s=slot: s())
            buttons.addWidget(button)

        self.model = QFileSystemModel(self)
        self.model.setFilter(QDir.AllDirs | QDir.Files | QDir.NoDotAndDotDot)
        self.tree = QTreeView()
        self.tree.setModel(self.model)
        self.tree.setHeaderHidden(True)
        for column in range(1, 4):           # name only: no size, type or date
            self.tree.hideColumn(column)
        self.tree.activated.connect(self._activated)
        self.tree.clicked.connect(self._activated)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 0, 4)
        layout.addWidget(self.title)
        layout.addLayout(buttons)
        layout.addWidget(self.tree)

    def set_folder(self, folder: Path) -> None:
        self.folder = folder
        self.title.setText(folder.name or str(folder))
        self.title.setToolTip(str(folder))
        self.tree.setRootIndex(self.model.setRootPath(str(folder)))

    def _path(self, index) -> Path:
        return Path(self.model.filePath(index))

    def _activated(self, index) -> None:
        path = self._path(index)
        if path.is_file():
            self.file_requested.emit(path)

    def _target_folder(self) -> Path | None:
        """Where a new item goes: the selected folder, or the selected file's folder."""
        index = self.tree.currentIndex()
        if not index.isValid():
            return self.folder
        path = self._path(index)
        return path if path.is_dir() else path.parent

    def _ask_name(self, title: str, default: str = "") -> str | None:
        name, ok = QInputDialog.getText(self, title, "Name:", text=default)
        name = name.strip()
        if not ok or not name:
            return None
        if name in (".", "..") or any(c in name for c in '\\/:*?"<>|'):
            QMessageBox.warning(self, title, 'A name can\'t contain \\ / : * ? " < > |')
            return None
        return name

    def new_file(self, name: str | None = None) -> None:
        folder = self._target_folder()
        name = name or (folder and self._ask_name("New file", "new_file.py"))
        if not folder or not name:
            return
        path = folder / name
        try:
            path.open("x").close()           # "x": never overwrite an existing file
        except OSError as e:
            QMessageBox.warning(self, "New file", f"Could not create the file:\n{e}")
            return
        self.file_requested.emit(path)

    def new_folder(self) -> None:
        folder = self._target_folder()
        name = folder and self._ask_name("New folder")
        if not name:
            return
        try:
            (folder / name).mkdir()
        except OSError as e:
            QMessageBox.warning(self, "New folder", f"Could not create the folder:\n{e}")

    def rename(self, path: Path) -> None:
        name = self._ask_name("Rename", path.name)
        if not name or name == path.name:
            return
        new = path.with_name(name)
        if new.exists() or not QFile.rename(str(path), str(new)):
            QMessageBox.warning(self, "Rename", f"Could not rename {path.name} to {name}.")
            return
        self.path_renamed.emit(path, new)

    def delete(self, path: Path) -> None:
        answer = QMessageBox.question(self, "Delete", f"Move “{path.name}” to the Recycle Bin?")
        if answer != QMessageBox.Yes:
            return
        if not QFile(str(path)).moveToTrash():
            QMessageBox.warning(self, "Delete", f"Could not delete {path.name}.")
            return
        self.path_deleted.emit(path)

    def _menu(self, point) -> None:
        index = self.tree.indexAt(point)
        if index.isValid():
            self.tree.setCurrentIndex(index)
        else:
            self.tree.clearSelection()
            self.tree.setCurrentIndex(index)
        menu = QMenu(self)
        menu.addAction("New file", lambda: self.new_file())
        menu.addAction("New folder", self.new_folder)
        if index.isValid():
            path = self._path(index)
            menu.addSeparator()
            menu.addAction("Rename…", lambda: self.rename(path))
            menu.addAction("Delete", lambda: self.delete(path))
        menu.exec(self.tree.viewport().mapToGlobal(point))
