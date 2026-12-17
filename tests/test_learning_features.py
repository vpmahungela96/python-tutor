"""Tests for exercise types, practice, streaks, the tracer and editor helpers."""

import os
import random
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from course import LessonFormatError, parse_lesson  # noqa: E402
from course.answers import check_prediction, check_quiz, normalize_output, shuffle_lines  # noqa: E402
from course.models import QuizQuestion  # noqa: E402
from progress import ProgressStore  # noqa: E402
from tracer import trace_sync  # noqa: E402

QUIZ = '''
id = "q"
title = "Quiz"
unit = "U"
order = 1
explanation = "x"
type = "quiz"
[[questions]]
question = "2 + 2?"
choices = ["3", "4"]
answer = 2
explain = "Maths."
'''

PREDICT = '''
id = "p"
title = "Predict"
unit = "U"
order = 1
explanation = "x"
type = "predict"
[exercise]
task = "What prints?"
code = "print({{n}} * 2)"
[tests]
expected_output = "{{out}}"
[[variants]]
n = 2
out = "4"
[[variants]]
n = 5
out = "10"
'''

ORDER = '''
id = "o"
title = "Order"
unit = "U"
order = 1
explanation = "x"
type = "order"
[exercise]
task = "Order them"
solution = "a = 1\\nb = a + 1\\nprint(b)"
[tests]
expected_output = "2"
'''


def problems(text):
    try:
        parse_lesson(text, "x.toml", "pack")
    except LessonFormatError as e:
        return "\n".join(e.problems)
    return ""


class LessonTypeTests(unittest.TestCase):
    def test_types_parse(self):
        quiz = parse_lesson(QUIZ, "q.toml", "pack")
        self.assertEqual((quiz.kind, quiz.tests, quiz.questions[0].answer), ("quiz", None, 1))
        predict = parse_lesson(PREDICT, "p.toml", "pack")
        self.assertEqual(predict.kind, "predict")
        self.assertEqual(predict.variant(1).starter_code, "print(5 * 2)")
        self.assertEqual(predict.variant(1).tests.runs[0].expected, "10")
        order = parse_lesson(ORDER, "o.toml", "pack")
        self.assertEqual(order.order_lines(), ["a = 1", "b = a + 1", "print(b)"])
        self.assertEqual(order.kind_label, "Put the lines in order")

    def test_type_mistakes_are_explained(self):
        self.assertIn('did you mean "quiz"', problems(QUIZ.replace('"quiz"', '"quizz"')))
        self.assertIn("from 1 to 2", problems(QUIZ.replace("answer = 2", "answer = 3")))
        self.assertIn("don't use a [tests]", problems(QUIZ + '[tests]\nexpected_output = "x"\n'))
        self.assertIn("at least 2 lines", problems(ORDER.replace('"a = 1\\nb = a + 1\\nprint(b)"', '"print(1)"')))
        self.assertIn("predict exercises need", problems(PREDICT.replace(
            'expected_output = "{{out}}"', 'expected_output = "{{out}}"\ninputs = ["x"]')))
        self.assertIn('only for  type = "predict"', problems(ORDER.replace('task = "Order them"',
                                                                          'task = "t"\ncode = "x"')))
        fix = ORDER.replace('"order"', '"fix"')
        self.assertIn('missing "starter_code"', problems(fix))


class AnswerTests(unittest.TestCase):
    def test_prediction_ignores_trailing_spaces_and_blank_edges(self):
        self.assertEqual(check_prediction("\n4  \n5\n\n", "4\n5"), (True, None))
        self.assertEqual(check_prediction("4\n6", "4\n5"), (False, 2))
        self.assertEqual(check_prediction("4", "4\n5"), (False, 2))
        self.assertEqual(normalize_output("a\r\nb"), ["a", "b"])

    def test_quiz(self):
        qs = [QuizQuestion("a", ["x", "y"], 1), QuizQuestion("b", ["x", "y"], 0)]
        self.assertEqual(check_quiz(qs, [1, None]), [True, False])
        self.assertEqual(check_quiz(qs, [1]), [True, False])

    def test_shuffle_never_leaves_lines_in_order(self):
        lines = ["a", "b", "c"]
        for seed in range(50):
            mixed = shuffle_lines(lines, random.Random(seed))
            self.assertNotEqual(mixed, lines)
            self.assertEqual(sorted(mixed), lines)
        self.assertEqual(shuffle_lines(["x", "x"]), ["x", "x"])     # nothing to shuffle


class PracticeAndStreakTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ProgressStore(Path(self.tmp.name) / "p.db")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_review_schedule(self):
        today = date(2026, 12, 1)
        self.store.record_check("p:a", True, "", today=today)
        self.assertEqual(self.store.due_for_review(today), [])                   # due tomorrow
        self.assertEqual(self.store.due_for_review(today + timedelta(days=1)), ["p:a"])
        days = self.store.record_practice("p:a", True, today=today + timedelta(days=1))
        self.assertEqual(days, 3)                                                 # box 2
        self.assertEqual(self.store.record_practice("p:a", True, today=today), 7)  # box 3
        self.assertEqual(self.store.record_practice("p:a", False, today=today), 1)  # back to box 1
        for _ in range(10):
            days = self.store.record_practice("p:a", True, today=today)
        self.assertEqual(days, 30)                                                # top box

    def test_lessons_passed_before_practice_existed_are_due(self):
        with self.store.conn:
            self.store.conn.execute("INSERT INTO progress (lesson_key, passed) VALUES ('p:old', 1)")
        self.assertIn("p:old", self.store.due_for_review())
        self.assertEqual(self.store.least_recently_practised()[0], "p:old")

    def test_streak(self):
        today = date(2026, 12, 10)
        self.assertEqual(self.store.streak(today), 0)
        for back in (3, 2, 1):
            self.store.record_check("p:x", True, "", today=today - timedelta(days=back))
        self.assertEqual(self.store.streak(today), 3)          # yesterday's streak still counts
        self.store.record_check("p:y", False, "", today=today)
        self.assertEqual(self.store.streak(today), 3)          # a failed check doesn't add a day
        self.store.record_check("p:y", True, "", today=today)
        self.assertEqual((self.store.streak(today), self.store.solved_today(today)), (4, 1))
        self.assertEqual(self.store.streak(today + timedelta(days=2)), 0)   # a missed day breaks it


class TracerTests(unittest.TestCase):
    def test_steps_variables_calls_and_output(self):
        code = ("def double(n):\n    return n * 2\n\n"
                "x = double(3)\nprint(x)\nname = input('Name? ')\n")
        t = trace_sync(code, ["Ana"])
        self.assertIsNone(t.error)
        events = [s.event for s in t.steps]
        self.assertIn("call", events)
        ret = next(s for s in t.steps if s.event == "return")
        self.assertEqual((ret.value, ret.stack[-1].name), ("6", "double()"))
        self.assertEqual([f.name for f in ret.stack], ["main program", "double()"])
        end = t.steps[-1]
        self.assertEqual(end.event, "end")
        self.assertEqual(end.stack[0].vars["x"], ("6", "int"))
        self.assertEqual(end.stack[0].vars["name"], ("'Ana'", "str"))
        self.assertEqual(t.output, "6\nName? Ana\n")
        before_print = next(s for s in t.steps if s.line == 5)
        self.assertEqual(t.output[:before_print.out], "")    # the print hasn't run yet

    def test_errors_loops_and_input(self):
        self.assertEqual(trace_sync("a = [1]\nprint(a[3])\n").error["line"], 2)
        self.assertEqual(trace_sync("if True\n    pass\n").error["type"], "SyntaxError")
        endless = trace_sync("while True:\n    pass\n", max_steps=200)
        self.assertTrue(endless.truncated)
        self.assertEqual(len(endless.steps), 200)
        self.assertTrue(trace_sync("a = input()\nb = input()\n", ["1"]).needs_input)
        # Only comments: no "line 0" step, just the end.
        self.assertEqual([(s.line, s.event) for s in trace_sync("# hi\n").steps], [(None, "end")])


class EditorHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from app.editor import CodeEditor
        self.ed = CodeEditor()

    def type(self, text):
        from PySide6.QtTest import QTest
        QTest.keyClicks(self.ed, text)

    def key(self, key, mods=None):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.keyClick(self.ed, key, mods or Qt.NoModifier)

    def test_auto_close_and_type_over(self):
        self.type('print("hi")')
        self.assertEqual(self.ed.toPlainText(), 'print("hi")')
        self.ed.setPlainText("")
        self.type("x = [1, 2]")
        self.assertEqual(self.ed.toPlainText(), "x = [1, 2]")

    def test_no_pair_in_words_and_backspace_pair(self):
        from PySide6.QtCore import Qt
        self.type("don't")
        self.assertEqual(self.ed.toPlainText(), "don't")
        self.ed.setPlainText("")
        self.type("(")
        self.key(Qt.Key_Backspace)
        self.assertEqual(self.ed.toPlainText(), "")

    def test_every_opener_closes_with_cursor_in_middle(self):
        for opener, closer in [("(", ")"), ("[", "]"), ("{", "}"), ('"', '"'), ("'", "'")]:
            self.ed.setPlainText("")
            self.type(opener)
            self.assertEqual(self.ed.toPlainText(), opener + closer)
            self.assertEqual(self.ed.textCursor().position(), 1)

    def test_string_prefixes_get_a_closing_quote(self):
        for typed, expected in [('print(f"', 'print(f"")'), ("x = r'", "x = r''"), ('rb"', 'rb""')]:
            self.ed.setPlainText("")
            self.type(typed)
            self.assertEqual(self.ed.toPlainText(), expected)
        self.ed.setPlainText("")
        self.type('"""')
        self.assertEqual(self.ed.toPlainText(), '"""')

    def test_wrap_selection(self):
        self.ed.setPlainText("hello")
        self.ed.selectAll()
        self.type('"')
        self.assertEqual(self.ed.toPlainText(), '"hello"')

    def test_toggle_comment(self):
        from PySide6.QtCore import Qt
        self.ed.setPlainText("if x:\n    y = 1\n\n    z = 2")
        self.ed.selectAll()
        self.key(Qt.Key_Slash, Qt.ControlModifier)
        self.assertEqual(self.ed.toPlainText(), "# if x:\n#     y = 1\n\n#     z = 2")
        self.key(Qt.Key_Slash, Qt.ControlModifier)
        self.assertEqual(self.ed.toPlainText(), "if x:\n    y = 1\n\n    z = 2")

    def test_read_only_blocks_helpers(self):
        from PySide6.QtCore import Qt
        self.ed.setPlainText("a")
        self.ed.setReadOnly(True)
        self.key(Qt.Key_Tab)
        self.type("(")
        self.assertEqual(self.ed.toPlainText(), "a")

    def test_replace_is_undoable_and_find_bar(self):
        from app.find_bar import FindBar
        self.ed.setPlainText("x = 1\nprint(x)")
        self.ed.replace_all_text("new")
        self.ed.undo()
        self.assertEqual(self.ed.toPlainText(), "x = 1\nprint(x)")
        bar = FindBar(self.ed)
        bar.find_edit.setText("x")
        self.assertEqual(bar.count(), 2)
        bar.replace_edit.setText("y")
        bar.replace_all()
        self.assertEqual(self.ed.toPlainText(), "y = 1\nprint(y)")
        self.ed.undo()                                    # one undo for the whole replace
        self.assertEqual(self.ed.toPlainText(), "x = 1\nprint(x)")


class LessonScreenTypeTests(unittest.TestCase):
    """The lesson screen with the new exercise kinds (no window shown)."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        import paths
        from app.lesson_screen import LessonScreen
        from course import Library
        self.tmp = tempfile.TemporaryDirectory()
        self.library = Library(paths.builtin_lessons_dir(), Path(self.tmp.name) / "packs")
        self.library.reload()
        self.store = ProgressStore(Path(self.tmp.name) / "p.db")
        self.screen = LessonScreen(self.library, self.store)
        self.core = {l.id: l for l in self.library.pack("core").lessons}

    def tearDown(self):
        self.screen.leave()
        self.store.close()
        self.tmp.cleanup()

    def wait(self, cond, sec=30):
        end = time.time() + sec
        while time.time() < end and not cond():
            self.app.processEvents()
            time.sleep(0.02)

    def test_predict_unlocks_run_after_a_guess(self):
        s = self.screen
        s.show_lesson(self.core["predict-elif"])
        self.assertFalse(s.run_act.isEnabled())
        self.assertTrue(s.workspace.editor.isReadOnly())
        s.predict_box.set_text("nonsense")
        s._check()
        self.assertTrue(s.run_act.isEnabled())
        s.predict_box.set_text(s.lesson.tests.runs[0].expected)
        s._check()
        self.assertTrue(s.passed)

    def test_order_and_quiz(self):
        s = self.screen
        s.show_lesson(self.core["order-function"])
        s.order_panel.set_lines(s.lesson.order_lines())
        s._answer_changed()
        s._check()
        self.wait(lambda: not s.checking)
        self.assertTrue(s.passed)

        s.show_lesson(self.core["quiz-first-steps"])
        for group, q in zip(s.quiz_panel.groups, s.lesson.questions):
            group.button(q.answer).click()
        s._check()
        self.assertTrue(s.passed)
        s.show_lesson(self.core["quiz-first-steps"])        # answers are remembered
        self.assertEqual(s.quiz_panel.picks(), [q.answer for q in s.lesson.questions])

    def test_practice_session(self):
        s = self.screen
        finished = []
        s.practice_finished.connect(lambda right, total: finished.append((right, total)))
        quiz = self.core["quiz-collections"]
        self.assertTrue(s.start_practice([quiz.key, "missing:lesson"]))
        self.assertEqual(len(s.practice), 1)                   # unknown lessons are skipped
        for group, q in zip(s.quiz_panel.groups, s.lesson.questions):
            group.button(q.answer).click()
        s._check()
        s._next()
        self.assertEqual(finished, [(1, 1)])
        self.assertEqual(self.store.due_for_review(), [])       # right first time: not due for 3 days


if __name__ == "__main__":
    unittest.main()
