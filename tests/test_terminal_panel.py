"""The desktop terminal panel: a real shell, the screen it draws, and its place in the window."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYTUTOR_DATA_DIR", tempfile.mkdtemp())
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.main_window import MainWindow  # noqa: E402
from app.terminal_view import TerminalView  # noqa: E402


def wait_for(condition, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.02)
    return False


def press(widget, key, text="", mods=Qt.NoModifier):
    widget.keyPressEvent(QKeyEvent(QEvent.KeyPress, key, mods, text))


def type_line(view, line):
    for char in line:
        press(view, 0, char)
    press(view, Qt.Key_Return, "\r")


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.view = TerminalView()
        self.view.resize(700, 300)
        self.view.show()
        app.processEvents()

    def test_scrollback_clear_and_shrinking_keep_the_right_lines(self):
        self.view.feed("first\r\nsecond")
        self.view.resize(700, 120)
        app.processEvents()
        self.assertEqual(self.view.text(), "first\nsecond")
        self.view.feed("".join(f"\r\nline {n}" for n in range(100)))
        self.assertIn("first", self.view.text())
        self.view.feed("\x1b[H\x1b[2J\x1b[3J")             # what `cls` sends
        self.assertEqual(self.view.text(), "")

    def test_split_and_unsupported_sequences(self):
        self.view.feed("\x1b[3")
        self.view.feed("1mred\x1b[0m \x1b[>4;2mplain")
        self.assertEqual(self.view.text(), "red plain")
        self.assertEqual(self.view.term.buffer[0][0].fg, "red")
        self.assertFalse(self.view.term.buffer[0][4].underscore)

    def test_full_screen_programs_give_the_screen_back(self):
        self.view.feed("before")
        self.view.feed("\x1b[?1049h\x1b[Hfull screen")
        self.view.feed("\x1b[?1049l")
        self.assertEqual(self.view.text(), "before")

    def test_keys(self):
        keys = self.view.key_sequence
        self.assertEqual(keys(Qt.Key_Up, Qt.NoModifier, ""), "\x1b[A")
        self.assertEqual(keys(Qt.Key_Left, Qt.ControlModifier, ""), "\x1b[1;5D")
        self.assertEqual(keys(Qt.Key_C, Qt.ControlModifier, "\x03"), "\x03")
        self.assertEqual(keys(Qt.Key_Tab, Qt.NoModifier, "\t"), "\t")
        self.assertEqual(keys(Qt.Key_F7, Qt.NoModifier, ""), "\x1b[18~")


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.window = MainWindow()

    def setUp(self):
        self.window.show()
        self.panel = self.window.terminal
        self.folder = Path(tempfile.mkdtemp())
        self.window.show_playground()
        self.window.playground.project.set_folder(self.folder)

    def tearDown(self):
        self.panel.shutdown()
        self.window.hide_terminal()

    def test_runs_commands_in_the_project_folder(self):
        self.window.playground.terminal_act.trigger()
        self.assertFalse(self.panel.isHidden())
        type_line(self.panel.view, "python -c \"open('made.txt','w').write('ok')\"")
        self.assertTrue(wait_for(lambda: (self.folder / "made.txt").exists()), self.panel.view.text())
        type_line(self.panel.view, "python -c \"print(input('Name? ') * 2)\"")
        self.assertTrue(wait_for(lambda: "Name?" in self.panel.view.text().split("print(")[-1]))
        type_line(self.panel.view, "Zed")
        self.assertTrue(wait_for(lambda: "ZedZed" in self.panel.view.text()), self.panel.view.text())

    def test_ctrl_c_stops_a_program(self):
        self.window.show_terminal()
        type_line(self.panel.view, "python -c \"import time; print('go', flush=True); time.sleep(60)\"")
        self.assertTrue(wait_for(lambda: "\ngo" in self.panel.view.text()), self.panel.view.text())
        press(self.panel.view, Qt.Key_C, "\x03", Qt.ControlModifier)
        self.assertTrue(wait_for(lambda: "KeyboardInterrupt" in self.panel.view.text()), self.panel.view.text())

    def test_maximize_hide_and_exit(self):
        self.window.show_terminal()
        self.panel.maximize_btn.click()
        self.assertTrue(self.window.stack.isHidden())
        self.panel.maximize_btn.click()
        self.assertFalse(self.window.stack.isHidden())
        self.panel.maximize_btn.click()
        process = self.panel.process
        self.window.hide_terminal()
        self.assertFalse(self.window.stack.isHidden())
        self.assertFalse(self.window.playground.terminal_act.isChecked())
        self.window.show_terminal()
        self.assertIs(self.panel.process, process)          # it kept running
        type_line(self.panel.view, "exit")
        self.assertTrue(wait_for(self.panel.isHidden))
        self.assertIsNone(self.panel.process)


if __name__ == "__main__":
    unittest.main()
