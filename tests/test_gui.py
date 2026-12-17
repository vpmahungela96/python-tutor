"""Window tests (run without showing anything on screen).

Errors inside Qt callbacks (like the syntax highlighter) don't stop the
program; they're only printed. These tests capture them and fail.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app.editor import CodeEditor  # noqa: E402
from app.theme import theme  # noqa: E402


class CallbackErrors:
    """Collects exceptions raised inside Qt callbacks."""

    def __enter__(self):
        self.errors = []
        self._old = sys.excepthook
        sys.excepthook = lambda *exc: self.errors.append(exc[1])
        return self

    def __exit__(self, *_):
        app.processEvents()
        sys.excepthook = self._old


SAMPLE = '''def greet(name):
    """Say hello."""   # a comment with "quotes"
    text = f"Hi {name}" + 'x'
    return text

for i in range(3):
    print(greet("Ana"), 1.5, self)
'''


class EditorTests(unittest.TestCase):
    def test_highlighting_and_theme_switch(self):
        with CallbackErrors() as caught:
            editor = CodeEditor()
            editor.setPlainText(SAMPLE + '"""unclosed\nstill string\n')
            for mode in ("system", "dark_modern", "light_modern", "dark_plus", "light_plus",
                         "dark_vs", "light_vs", "dark", "light"):
                theme.apply(mode)
                app.processEvents()
            editor.set_font_size(18)
        self.assertEqual(caught.errors, [])

    def test_error_line_cleared_by_typing(self):
        editor = CodeEditor()
        editor.setPlainText("a = 1\nb = 2\nc = oops\n")
        editor.mark_error_line(3)
        self.assertEqual(editor._error_line, 3)
        editor.insertPlainText("x")
        self.assertIsNone(editor._error_line)

    def test_bad_line_number_ignored(self):
        editor = CodeEditor()
        editor.setPlainText("a = 1")
        editor.mark_error_line(99)
        self.assertIsNone(editor._error_line)


class WindowTests(unittest.TestCase):
    def test_every_lesson_renders_in_both_themes(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["PYTUTOR_DATA_DIR"] = tmp
            try:
                from app.main_window import MainWindow
                with CallbackErrors() as caught:
                    w = MainWindow()
                    screen = w.lesson_screen
                    for mode in ("light_plus", "dark_modern"):
                        w._set_theme(mode)
                        for base in w.library.pack("core").lessons:
                            for i in range(base.variant_count):
                                screen.show_lesson(base)
                                screen.lesson = base.variant(i)
                                screen._render()
                        w.show_home()
                        w.show_playground()
                    w.progress.close()
                self.assertEqual(caught.errors, [])
            finally:
                os.environ.pop("PYTUTOR_DATA_DIR", None)


if __name__ == "__main__":
    unittest.main()
