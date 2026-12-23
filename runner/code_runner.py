"""Runs learner code safely in a separate Python process.

Why a separate process?
- If the learner's code crashes or loops forever, the app keeps working.
- We can stop it at any time (Stop button or time limit).

The runner is asynchronous: output arrives through Qt signals while the
program is still running, so print() appears live and input() works.
"""

import codecs
import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

import packages


def default_python() -> str:
    """The Python interpreter used to run learner code.

    After a package has been installed this is the app's own environment (see
    packages.py); until then, the Python running the app. In Stage 6 the
    installer will bundle its own interpreter and this will point to it.
    """
    return packages.env_python() or sys.executable


class CodeRunner(QObject):
    started = Signal()
    output = Signal(str)          # normal text the program printed
    error = Signal(str)           # error text (tracebacks etc.)
    finished = Signal(int, str)   # exit code, reason: "done" | "stopped" | "timeout" | "failed"

    def __init__(self, python_exe: str | None = None, time_limit_s: int = 30, parent=None):
        super().__init__(parent)
        self._fixed_python = python_exe
        self.python_exe = python_exe or default_python()
        self.time_limit_s = time_limit_s

        self._process: QProcess | None = None
        self._temp_dir: Path | None = None
        self._stop_reason = "done"
        self._script_ref = ""
        self._out_decoder = None
        self._err_decoder = None

        # The time limit restarts whenever the learner types input, so a
        # program waiting on input() is not killed while they think.
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)

    # ----- public API -------------------------------------------------

    def is_running(self) -> bool:
        return self._process is not None and self._process.state() != QProcess.NotRunning

    def run(self, code: str, path: Path | None = None) -> None:
        """Run code. With a path (a saved file), run that file from its folder, so it
        can import the files next to it and open them by name."""
        if self.is_running():
            return

        # Looked up on every run: installing a first package changes it.
        self.python_exe = self._fixed_python or default_python()

        if path is None:
            self._temp_dir = Path(tempfile.mkdtemp(prefix="pytutor_"))
            script, folder = self._temp_dir / "main.py", self._temp_dir
            script.write_text(code, encoding="utf-8")
            options = ["-I"]
        else:
            script = Path(path).resolve()
            folder = script.parent
            # Not -I: that would stop the file importing its neighbours.
            # -B: no __pycache__ folders in the learner's project.
            options = ["-E", "-s", "-B"]
        # Tracebacks name this temporary file; show learners "your code" instead.
        self._script_ref = f'File "{script}"'

        self._stop_reason = "done"
        self._out_decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._err_decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")

        proc = QProcess(self)
        proc.setWorkingDirectory(str(folder))
        proc.readyReadStandardOutput.connect(self._read_stdout)
        proc.readyReadStandardError.connect(self._read_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._process = proc

        # -I  isolated: ignore user site-packages and PYTHON* settings
        # -u  unbuffered: print() output shows up immediately
        # -X utf8: consistent text encoding on Windows
        proc.start(self.python_exe, [*options, "-u", "-X", "utf8", str(script)])
        self._restart_timer()
        self.started.emit()

    def send_input(self, text: str) -> None:
        """Send one line of input to a program waiting on input()."""
        if self.is_running():
            self._process.write((text + "\n").encode("utf-8"))
            self._restart_timer()

    def stop(self) -> None:
        if self.is_running():
            self._stop_reason = "stopped"
            self._process.kill()

    # ----- internals --------------------------------------------------

    def _restart_timer(self) -> None:
        if self.time_limit_s > 0:
            self._timer.start(self.time_limit_s * 1000)

    def _on_timeout(self) -> None:
        if self.is_running():
            self._stop_reason = "timeout"
            self._process.kill()

    def _read_stdout(self) -> None:
        data = bytes(self._process.readAllStandardOutput())
        text = self._out_decoder.decode(data)
        if text:
            self.output.emit(text)

    def _read_stderr(self) -> None:
        data = bytes(self._process.readAllStandardError())
        text = self._err_decoder.decode(data)
        if self._script_ref:
            text = text.replace(self._script_ref, 'File "your code"')
        if text:
            self.error.emit(text)

    def _on_error(self, err) -> None:
        if err == QProcess.FailedToStart:
            self.error.emit(f"Could not start Python ({self.python_exe}).\n")
            self._stop_reason = "failed"
            self._cleanup(-1)

    def _on_finished(self, exit_code: int, _status) -> None:
        # Flush anything still waiting in the pipes.
        self._read_stdout()
        self._read_stderr()
        self._cleanup(exit_code)

    def _cleanup(self, exit_code: int) -> None:
        self._timer.stop()
        if self._process is not None:
            self._process.deleteLater()
            self._process = None
        if self._temp_dir is not None:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
            self._temp_dir = None
        self.finished.emit(exit_code, self._stop_reason)
