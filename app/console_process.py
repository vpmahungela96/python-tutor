"""A shell running in a real console: Command Prompt on Windows (no drawing here).

On Windows this uses ConPTY (through pywinpty), the same console interface VS
Code uses, so cmd.exe and everything started from it behave as they normally
do. Elsewhere it runs the system shell, which is handy for development.
"""

import codecs
import os
import subprocess
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from runner import default_python

WINDOWS = os.name == "nt"


def shell_environment() -> dict:
    """The computer's environment, with `python` and `pip` meaning the ones ▶ Run uses."""
    env = dict(os.environ)
    python_dir = Path(default_python()).parent
    folders = [str(python_dir)]
    if WINDOWS and python_dir.name.lower() != "scripts":
        folders.append(str(python_dir / "Scripts"))           # where pip.exe is
    key = next((k for k in env if k.upper() == "PATH"), "PATH")
    env[key] = os.pathsep.join(folders + [env.get(key, "")])
    if not WINDOWS:
        env["TERM"] = "xterm-256color"
    return env


class ConsoleProcess(QObject):
    received = Signal(str)        # text and control codes from the console
    exited = Signal()             # the shell ended by itself

    def __init__(self, folder: str, rows: int, columns: int):
        super().__init__()
        self._closed = False
        if WINDOWS:
            from winpty import PtyProcess

            self._pty = PtyProcess.spawn([os.environ.get("COMSPEC", "cmd.exe")], cwd=folder,
                                         env=shell_environment(), dimensions=(rows, columns))
        else:
            self._open_posix(folder, rows, columns)
        threading.Thread(target=self._read_loop, daemon=True).start()

    def _open_posix(self, folder: str, rows: int, columns: int) -> None:
        master, slave = os.openpty()
        self._fd = master
        self.resize(rows, columns)
        self._child = subprocess.Popen([os.environ.get("SHELL", "/bin/sh")], cwd=folder,
                                       env=shell_environment(), stdin=slave, stdout=slave,
                                       stderr=slave, preexec_fn=lambda: os.login_tty(0))
        os.close(slave)
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")

    def _read_loop(self) -> None:
        try:
            while True:
                if WINDOWS:
                    text = self._pty.read(65536)
                else:
                    data = os.read(self._fd, 65536)
                    if not data:
                        break
                    text = self._decoder.decode(data)
                if text and not self._closed:
                    self.received.emit(text)
        except (EOFError, OSError):
            pass
        if not self._closed:
            self.exited.emit()

    def write(self, text: str) -> None:
        if self._closed or not text:
            return
        try:
            if WINDOWS:
                self._pty.write(text)
            else:
                data = text.encode("utf-8")
                while data:
                    data = data[os.write(self._fd, data):]
        except (EOFError, OSError):
            pass

    def resize(self, rows: int, columns: int) -> None:
        if self._closed:
            return
        try:
            if WINDOWS:
                self._pty.setwinsize(rows, columns)
            else:
                import fcntl
                import struct
                import termios

                fcntl.ioctl(self._fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
        except (EOFError, OSError):
            pass

    def close(self) -> None:
        """Stop the shell and everything still running in it."""
        if self._closed:
            return
        self._closed = True
        try:
            if WINDOWS:
                if self._pty.isalive():
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(self._pty.pid)],
                                   capture_output=True, timeout=5,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                self._pty.close(force=True)
            else:
                import signal

                if self._child.poll() is None:
                    os.killpg(self._child.pid, signal.SIGKILL)
                self._child.wait(timeout=2)
        except (EOFError, OSError, subprocess.SubprocessError):
            pass
