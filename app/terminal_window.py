"""The Terminal window: Python line by line, with pip install / uninstall / list."""

import codecs

from PySide6.QtCore import QEvent, QProcess, Qt
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

import packages
import paths
import terminal_repl
from runner import default_python

from .background import BackgroundTask


class TerminalWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Terminal")
        self.resize(760, 520)
        font = QFont("Consolas", 11)
        font.setStyleHint(QFont.Monospace)

        self.screen = QPlainTextEdit()
        self.screen.setReadOnly(True)
        self.screen.setFont(font)
        self.prompt = QLabel(">>>")
        self.prompt.setFont(font)
        self.entry = QLineEdit()
        self.entry.setFont(font)
        self.entry.returnPressed.connect(self._enter)
        self.entry.installEventFilter(self)
        stop = QPushButton("■ Restart")
        stop.setToolTip("Stop what is running and start afresh (variables are forgotten)")
        stop.setAutoDefault(False)
        stop.clicked.connect(self.restart)

        row = QHBoxLayout()
        row.addWidget(self.prompt)
        row.addWidget(self.entry, 1)
        row.addWidget(stop)
        layout = QVBoxLayout(self)
        layout.addWidget(self.screen, 1)
        layout.addLayout(row)

        self.history: list[str] = []
        self._at = 0
        self._process: QProcess | None = None
        self._python = ""
        self._waiting = False          # True while the program is ready for a new line
        self.task = BackgroundTask(self)
        self.task.done.connect(self._pip_done)
        self.task.failed.connect(self._pip_failed)

        self._write("Type help to see what works here.\n")
        self._start()

    # ----- the Python process ------------------------------------------

    def _start(self) -> None:
        self._python = default_python()
        self._buffer = ""
        self._waiting = False
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.setWorkingDirectory(str(paths.data_dir()))
        proc.readyReadStandardOutput.connect(self._read)
        proc.finished.connect(lambda *_: self._write("\nPython stopped. Press ■ Restart.\n"))
        self._process = proc
        proc.start(self._python, ["-I", "-u", "-X", "utf8", str(paths.app_root() / "terminal_repl.py")])

    def shutdown(self) -> None:
        if self._process is not None:
            self._process.blockSignals(True)
            self._process.kill()
            self._process.waitForFinished(2000)
            self._process.deleteLater()
            self._process = None

    def restart(self) -> None:
        self.shutdown()
        self._write("\n— restarted —\n")
        self.prompt.setText(">>>")
        self._start()

    def _read(self) -> None:
        self._buffer += self._decoder.decode(bytes(self._process.readAllStandardOutput()))
        for marker, prompt in ((terminal_repl.READY, ">>>"), (terminal_repl.MORE, "...")):
            if marker in self._buffer:
                self._buffer = self._buffer.replace(marker, "")
                self.prompt.setText(prompt)
                self._waiting = True
        # Keep back a marker that has only partly arrived.
        cut = self._buffer.rfind("\x01")
        if cut < 0:
            cut = len(self._buffer)
        self._write(self._buffer[:cut])
        self._buffer = self._buffer[cut:]

    # ----- typing ------------------------------------------------------

    def _write(self, text: str) -> None:
        if text:
            self.screen.moveCursor(QTextCursor.End)
            self.screen.insertPlainText(text)
            self.screen.moveCursor(QTextCursor.End)

    def _enter(self) -> None:
        if self.task.is_busy():
            return
        line = self.entry.text()
        self.entry.clear()
        if line.strip():
            self.history.append(line)
        self._at = len(self.history)
        if not self._waiting:                    # a program is waiting on input()
            self._write(line + "\n")
            self._send(line)
            return
        self._write(f"{self.prompt.text()} {line}\n")
        command, name = terminal_repl.parse_command(line) if self.prompt.text() == ">>>" else ("python", "")
        if command == "help":
            self._write(terminal_repl.HELP)
        elif command == "clear":
            self.screen.clear()
        elif command == "list":
            self._write("".join(f"{n} {v}\n" for n, v in packages.installed()) or "Nothing installed yet.\n")
        elif command in ("install", "uninstall"):
            job = packages.install if command == "install" else packages.uninstall
            self._command = command
            self._write(f"Working on it… ({command} {name})\n")
            self.task.start(lambda: job(name))
        else:
            self._waiting = False
            self._send(line)

    def _send(self, line: str) -> None:
        if self._process is not None:
            self._process.write((line + "\n").encode("utf-8"))

    def _pip_done(self, job: int, _result) -> None:
        if not self.task.current(job):
            return
        self._write("Done.\n")
        # A first install creates a new environment; a removed package may still be loaded.
        if self._command == "uninstall" or default_python() != self._python:
            self.restart()

    def _pip_failed(self, job: int, message: str) -> None:
        if self.task.current(job):
            self._write(message + "\n")

    def eventFilter(self, obj, event) -> bool:
        if obj is self.entry and event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            step = -1 if event.key() == Qt.Key_Up else 1
            self._at = max(0, min(len(self.history), self._at + step))
            self.entry.setText(self.history[self._at] if self._at < len(self.history) else "")
            return True
        return super().eventFilter(obj, event)
