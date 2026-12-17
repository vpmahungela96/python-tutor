"""Checks a learner's answer and turns the result into friendly feedback."""

import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from course.models import Tests
from runner import CodeRunner, default_python

from .evaluate import CheckResult, evaluate
from .harness import build_harness, new_token

# Generous on purpose: on slow or busy computers just starting Python can
# take seconds, and a correct answer must never fail as "too slow".
CHECK_TIME_LIMIT_S = 20


# ----- running a check ----------------------------------------------------

def check_sync(code: str, tests: Tests, python_exe: str | None = None,
               time_limit_s: int = CHECK_TIME_LIMIT_S) -> CheckResult:
    """Blocking check, used by tests and the pack tools."""
    token = new_token()
    with tempfile.TemporaryDirectory(prefix="pytutor_check_") as tmp:
        script = Path(tmp) / "check.py"
        script.write_text(build_harness(code, tests, token), encoding="utf-8")
        try:
            proc = subprocess.run([python_exe or default_python(), "-I", "-u", "-X", "utf8", str(script)],
                                  cwd=tmp, input="", capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=time_limit_s)
        except subprocess.TimeoutExpired:
            return evaluate(tests, "", "", "timeout", token, code)
    return evaluate(tests, proc.stdout, proc.stderr, "done", token, code)


class Checker(QObject):
    """Non-blocking check for the app: the window stays responsive."""
    checked = Signal(object)  # CheckResult

    def __init__(self, parent=None):
        super().__init__(parent)
        self._out: list[str] = []
        self._err: list[str] = []
        self._tests: Tests | None = None
        self._token = ""
        self._code = ""
        self._runner = CodeRunner(time_limit_s=CHECK_TIME_LIMIT_S, parent=self)
        self._runner.output.connect(self._on_out)
        self._runner.error.connect(self._on_err)
        self._runner.finished.connect(self._on_finished)

    def is_busy(self) -> bool:
        return self._runner.is_running()

    def check(self, code: str, tests: Tests) -> None:
        if self.is_busy():
            return
        self._out, self._err = [], []
        self._tests, self._token, self._code = tests, new_token(), code
        self._runner.run(build_harness(code, tests, self._token))

    def stop(self) -> None:
        self._runner.stop()

    def _on_out(self, text: str) -> None:
        self._out.append(text)

    def _on_err(self, text: str) -> None:
        self._err.append(text)

    def _on_finished(self, _exit_code: int, reason: str) -> None:
        self.checked.emit(evaluate(self._tests, "".join(self._out), "".join(self._err),
                                   reason, self._token, self._code))
