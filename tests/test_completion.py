"""Tests for word suggestions while typing."""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from completion import blank_strings_and_comments, insertion, suggest  # noqa: E402


def names(code_with_bar, forced=False):
    pos = code_with_bar.index("|")
    code = code_with_bar.replace("|", "")
    return [s.text for s in suggest(code, pos, forced)[1]]


class SuggestionTests(unittest.TestCase):
    def test_own_variables_first(self):
        code = "total_price = 0\ntax_rate = 0.15\n"
        self.assertEqual(names(code + "ta|"), ["tax_rate"])
        self.assertEqual(names(code + "to|"), ["total_price"])

    def test_needs_two_letters_unless_forced(self):
        self.assertEqual(names("tax = 1\nt|"), [])
        self.assertIn("tax", names("tax = 1\nt|", forced=True))

    def test_functions_parameters_loops_imports(self):
        self.assertEqual(names("def greet(name, times=2):\n    na|"), ["name"])
        self.assertEqual(names("def greet(name, times=2):\n    ti|"), ["times"])
        self.assertEqual(names("def greet(n):\n    pass\ngr|"), ["greet"])
        self.assertIn("fruit", names("for fruit in fruits:\n    fr|"))
        self.assertEqual(names("import random\nran|"), ["random", "range"])   # own name first
        self.assertIn("i", names("for i, item in enumerate(x):\n    |", forced=True))

    def test_builtins_and_keywords(self):
        self.assertEqual(names("pr|"), ["print"])
        self.assertEqual(names("whi|"), ["while"])
        self.assertEqual(names("Pri|"), ["print"])          # different case still found
        self.assertIn("len", names("le|"))

    def test_nearest_definition_first(self):
        code = "count_a = 1\n" + "x = 1\n" * 30 + "count_b = 2\nco|"
        self.assertEqual(names(code)[:2], ["count_b", "count_a"])

    def test_quiet_in_strings_comments_and_new_names(self):
        self.assertEqual(names('tax = 1\nprint("ta|")'), [])
        self.assertEqual(names("tax = 1\n# ta|"), [])
        self.assertEqual(names('tax = 1\ns = """\nta|\n"""'), [])
        self.assertEqual(names("tax = 1\ndef ta|"), [])
        self.assertEqual(names("tax = 1\nfor ta|"), [])
        self.assertEqual(names("tax = 1\ntax|"), [])         # already fully typed
        self.assertEqual(names("x = 12|"), [])               # numbers

    def test_the_word_being_typed_is_not_suggested(self):
        self.assertEqual(names("tota|"), [])

    def test_methods_after_a_dot(self):
        self.assertEqual(names('name = input("? ")\nname.up|'), ["upper"])
        self.assertIn("append", names("items = []\nitems.|"))
        self.assertIn("append", names('words = "a b".split()\nwords.|'))
        self.assertIn("get", names('ages = {"a": 1}\nages.|'))
        self.assertIn("add", names("seen = {1, 2}\nseen.|"))
        self.assertEqual(names("import random\nrandom.ch|"), ["choice"])
        self.assertEqual(names("import math\nmath.p|"), ["pi", "pow"])
        self.assertEqual(names("x = 5\nx.|"), [])            # unknown type: say nothing

    def test_insertion_adds_brackets_for_calls(self):
        _, items = suggest("pr", 2)
        self.assertEqual(insertion(items[0], ""), ("print()", 1))
        self.assertEqual(insertion(items[0], "("), ("print", 0))
        _, items = suggest("tax = 1\nta", 10)
        self.assertEqual(insertion(items[0], ""), ("tax", 0))

    def test_blanking_keeps_positions(self):
        code = 'a = "hi" # note\nb'
        blanked, inside = blank_strings_and_comments(code)
        self.assertEqual(len(blanked), len(code))
        self.assertNotIn("hi", blanked)
        self.assertNotIn("note", blanked)
        self.assertFalse(inside)
        self.assertTrue(blank_strings_and_comments('x = "abc')[1])


class EditorPopupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from app.editor import CodeEditor
        self.ed = CodeEditor()
        self.ed.resize(600, 400)
        self.ed.show()
        self.ed.setFocus()

    def tearDown(self):
        self.ed.close()

    def at_end(self, code):
        self.ed.setPlainText(code)
        c = self.ed.textCursor()
        c.movePosition(c.MoveOperation.End)
        self.ed.setTextCursor(c)

    def keys(self, text):
        from PySide6.QtTest import QTest
        QTest.keyClicks(self.ed, text)      # (no "\n" here: QTest crashes on it)

    def press(self, key, mods=None):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.keyClick(self.ed, key, mods or Qt.NoModifier)

    def shown(self):
        return [s.text for s in self.ed._popup.items] if self.ed.completion_visible() else None

    def last_line(self):
        return self.ed.toPlainText().splitlines()[-1]

    def test_enter_and_tab_accept(self):
        from PySide6.QtCore import Qt
        self.at_end("tax_rate = 0.15\n")
        self.keys("ta")
        self.assertEqual(self.shown(), ["tax_rate"])
        self.press(Qt.Key_Return)
        self.assertEqual(self.last_line(), "tax_rate")
        self.assertIsNone(self.shown())
        self.press(Qt.Key_Return)                     # list closed: Enter is a new line again
        self.keys("pr")
        self.press(Qt.Key_Tab)
        self.assertEqual(self.last_line(), "print()")
        self.assertEqual(self.ed.textCursor().positionInBlock(), 6)   # inside the brackets

    def test_arrows_escape_and_narrowing(self):
        from PySide6.QtCore import Qt
        self.at_end("")
        self.keys("wh")
        self.assertEqual(self.shown(), ["while"])
        self.press(Qt.Key_Escape)
        self.assertIsNone(self.shown())
        self.at_end("")
        self.press(Qt.Key_Space, Qt.ControlModifier)
        self.keys("w")
        self.assertEqual(self.shown(), ["while", "with"])
        self.press(Qt.Key_Down)
        self.press(Qt.Key_Return)
        self.assertEqual(self.last_line(), "with")

    def test_typing_other_characters_closes_it(self):
        self.at_end("tax = 1\n")
        self.keys("ta")
        self.assertIsNotNone(self.shown())
        self.keys(" ")
        self.assertIsNone(self.shown())
        self.assertEqual(self.last_line(), "ta ")

    def test_backspace_keeps_it_updated(self):
        from PySide6.QtCore import Qt
        self.at_end("total = 1\ntax = 2\n")
        self.keys("tot")
        self.assertEqual(self.shown(), ["total"])
        self.press(Qt.Key_Backspace)
        self.assertEqual(self.shown(), ["total"])
        self.press(Qt.Key_Backspace)
        self.assertIsNone(self.shown())               # one letter: too short

    def test_undo_after_accepting(self):
        from PySide6.QtCore import Qt
        self.at_end("tax_rate = 1\n")
        self.keys("ta")
        self.press(Qt.Key_Return)
        self.ed.undo()
        self.assertEqual(self.last_line(), "ta")

    def test_off_and_read_only(self):
        self.ed.set_completion_enabled(False)
        self.at_end("tax = 1\n")
        self.keys("ta")
        self.assertIsNone(self.shown())
        self.ed.set_completion_enabled(True)
        self.ed.setReadOnly(True)
        self.keys("ta")
        self.assertIsNone(self.shown())


if __name__ == "__main__":
    unittest.main()
