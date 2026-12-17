"""Tests for the code runner.  Run with:  python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from runner import CodeRunner

# A full QApplication (not QCoreApplication) so the window tests in the
# same test run can create widgets too.
app = QApplication.instance() or QApplication([])


def run_code(code, inputs=(), time_limit_s=10, stop_after_ms=None):
    """Run code and wait for it to finish. Returns (stdout, stderr, exit_code, reason)."""
    runner = CodeRunner(time_limit_s=time_limit_s)
    out, err, result = [], [], {}
    loop = QEventLoop()
    runner.output.connect(out.append)
    runner.error.connect(err.append)

    def done(code_, reason):
        result.update(code=code_, reason=reason)
        loop.quit()

    runner.finished.connect(done)
    runner.run(code)
    for line in inputs:
        runner.send_input(line)
    if stop_after_ms is not None:
        QTimer.singleShot(stop_after_ms, runner.stop)
    QTimer.singleShot(20000, loop.quit)  # safety net so tests never hang
    loop.exec()
    return "".join(out), "".join(err), result.get("code"), result.get("reason")


class CodeRunnerTests(unittest.TestCase):
    def test_print(self):
        out, err, code, reason = run_code('print("hi")\nprint(2 + 3)')
        self.assertEqual(out.splitlines(), ["hi", "5"])
        self.assertEqual((code, reason), (0, "done"))

    def test_unicode(self):
        out, *_ = run_code('print("héllo ✓ 你好")')
        self.assertEqual(out.strip(), "héllo ✓ 你好")

    def test_input(self):
        out, *_ = run_code('n = input("Name? ")\nprint("Hi", n)', inputs=["Ana"])
        self.assertIn("Hi Ana", out)

    def test_error_goes_to_stderr(self):
        out, err, code, reason = run_code("print(1/0)")
        self.assertIn("ZeroDivisionError", err, f"exit code {code}, reason {reason}, stdout {out!r}")
        self.assertNotEqual(code, 0)
        self.assertEqual(reason, "done")

    def test_endless_loop_times_out(self):
        *_, reason = run_code("while True:\n    pass", time_limit_s=1)
        self.assertEqual(reason, "timeout")

    def test_stop(self):
        *_, reason = run_code("import time\ntime.sleep(30)", stop_after_ms=500)
        self.assertEqual(reason, "stopped")


if __name__ == "__main__":
    unittest.main()
