"""The Packages window: search for a package, install it, remove it."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QVBoxLayout)

import package_info
import packages

from .background import BackgroundTask


class PackagesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Packages")
        self.resize(560, 560)
        self._info: dict | None = None
        self._after = None                  # what to do with the running job's result
        self.task = BackgroundTask(self)
        self.task.done.connect(self._done)
        self.task.failed.connect(self._failed)

        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search, or type a package's exact name")
        self.search_box.textChanged.connect(self._search)
        self.search_box.returnPressed.connect(self._look_up)
        self.look_btn = QPushButton("Look up")
        self.look_btn.setAutoDefault(False)
        self.look_btn.clicked.connect(self._look_up)
        row = QHBoxLayout()
        row.addWidget(self.search_box, 1)
        row.addWidget(self.look_btn)

        self.results = QListWidget()
        self.results.itemClicked.connect(self._pick)
        self.results.itemActivated.connect(self._pick)
        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.PlainText)
        self.install_btn = QPushButton("Install")
        self.install_btn.setAutoDefault(False)
        self.install_btn.setEnabled(False)
        self.install_btn.clicked.connect(self._install)

        self.mine = QListWidget()
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setAutoDefault(False)
        self.remove_btn.clicked.connect(self._remove)

        layout = QVBoxLayout(self)
        layout.addLayout(row)
        layout.addWidget(self.results, 2)
        layout.addWidget(self.details)
        layout.addWidget(self.install_btn)
        layout.addWidget(QLabel("Installed by you"))
        layout.addWidget(self.mine, 1)
        layout.addWidget(self.remove_btn)
        self._search("")
        self._show_installed()

    def _search(self, text: str) -> None:
        self.results.clear()
        for found in package_info.search(text):
            item = QListWidgetItem(f"{found['name']}  —  {found['summary']}")
            item.setData(Qt.UserRole, found["name"])
            self.results.addItem(item)

    def _pick(self, item: QListWidgetItem) -> None:
        self.search_box.setText(item.data(Qt.UserRole))
        self._look_up()

    def _show_installed(self) -> None:
        self.mine.clear()
        for name, version in packages.installed():
            item = QListWidgetItem(f"{name} {version}")
            item.setData(Qt.UserRole, name)
            self.mine.addItem(item)
        self.remove_btn.setEnabled(self.mine.count() > 0)

    def _start(self, message: str, job, after) -> None:
        if self.task.is_busy():
            return
        self.details.setText(message)
        for widget in (self.look_btn, self.install_btn, self.remove_btn):
            widget.setEnabled(False)
        self._after = after
        self.task.start(job)

    def _idle(self) -> None:
        self.look_btn.setEnabled(True)
        self.install_btn.setEnabled(self._info is not None)
        self._show_installed()

    def _done(self, job: int, result) -> None:
        if self.task.current(job):
            self._after(result)
            self._idle()

    def _failed(self, job: int, message: str) -> None:
        if self.task.current(job):
            self.details.setText(message)
            self._idle()

    def _look_up(self) -> None:
        name = self.search_box.text()
        self._info = None
        self._start("Looking it up…", lambda: packages.lookup(name), self._show_info)

    def _show_info(self, info: dict) -> None:
        self._info = info
        self.details.setText(f"{info['name']} {info['version']}\n{info['summary']}")

    def _install(self) -> None:
        name = self._info["name"]
        answer = QMessageBox.question(
            self, "Install package",
            f"Install “{name}” from PyPI?\n\nPackages can run any code on this computer. "
            "Check the name is spelled right and only install packages you trust.")
        if answer == QMessageBox.Yes:
            self._start(f"Installing {name}… The first time can take a few minutes.",
                        lambda: packages.install(name),
                        lambda _: self.details.setText(f"✓ {name} is installed. You can import it now."))

    def _remove(self) -> None:
        item = self.mine.currentItem()
        if item is None:
            return
        name = item.data(Qt.UserRole)
        if QMessageBox.question(self, "Remove package", f"Remove “{name}”?") == QMessageBox.Yes:
            self._start(f"Removing {name}…", lambda: packages.uninstall(name),
                        lambda _: self.details.setText(f"{name} was removed."))

    def done(self, result: int) -> None:
        if self.task.is_busy():          # closing half-way through an install would hide the outcome
            return
        super().done(result)
