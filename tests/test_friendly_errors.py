"""Friendly error explanations, tested against the real messages of the
Python running the tests (so a new Python version with different wording
shows up here)."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from checker import check_sync  # noqa: E402
from course.models import OutputRun, Tests  # noqa: E402
from friendly_errors import explain, parse_described, parse_traceback  # noqa: E402

# code → a phrase the explanation must contain
CASES = {
    'pritn("hi")': "Did you mean `print`",
    "print(hello)": 'put it in quotes',
    "if 1 > 0\n    print(1)": "colon",
    'print("hi"': "never closed",
    'print("hi)': "closing quote",
    "x = 5\nif x = 5:\n    print(x)": "`==`",
    "5 = x": "left side of `=`",
    "if True:\nprint(1)": "must be indented",
    "x = 1\n    y = 2": "shouldn't be",
    "print(“hi”)": "Curly quotes",
    'print("Age: " + 12)': "str()",
    'print("5" < 3)': "int() first",
    "def f(a, b):\n    return a\nf(1)": "left out 'b'",
    "def f(a):\n    return a\nf(1, 2)": "expects 1",
    'int("2.5")': "float()",
    "1 / 0": "divided by zero",
    "[1, 2][5]": "start at 0",
    'd = {"a": 1}\nd["b"]': "no key 'b'",
    "x = [3, 1].sort()\nx.append(1)": "None",
    "c = 0\ndef f():\n    c += 1\nf()": "inside a function",
    "def f():\n    f()\nf()": "calling itself",
}


def run(code):
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "main.py"
        script.write_text(code, encoding="utf-8")
        p = subprocess.run([sys.executable, "-X", "utf8", str(script)], capture_output=True,
                           text=True, encoding="utf-8", cwd=tmp)
        return p.stderr.replace(f'File "{script}"', 'File "your code"')


class ExplainTests(unittest.TestCase):
    def test_real_errors(self):
        for code, phrase in CASES.items():
            with self.subTest(code=code):
                info = parse_traceback(run(code))
                self.assertIsNotNone(info)
                tip = explain(info.type, info.message, code)
                self.assertIsNotNone(tip)
                self.assertIn(phrase, tip)

    def test_line_number_is_in_learner_code(self):
        info = parse_traceback(run("x = 1\ny = 2\nprint(z)"))
        self.assertEqual((info.type, info.line), ("NameError", 3))

    def test_typo_of_own_variable(self):
        tip = explain("NameError", "name 'totl' is not defined", "total = 0\nprint(totl)")
        self.assertIn("`total`", tip)

    def test_parse_described(self):
        info = parse_described("NameError: name 'x' is not defined (line 2)")
        self.assertEqual((info.type, info.message, info.line), ("NameError", "name 'x' is not defined", 2))

    def test_unknown_error_gives_none(self):
        self.assertIsNone(explain("SomeOddError", "strange"))


class CheckerTipTests(unittest.TestCase):
    def test_check_includes_tip_and_line(self):
        tests = Tests("output", runs=[OutputRun((), "hi")])
        r = check_sync('x = 1\npritn("hi")', tests)
        self.assertFalse(r.passed)
        self.assertEqual(r.error_line, 2)
        self.assertIn("`print`", r.tip)

    def test_indentation_error_named_correctly(self):
        r = check_sync("if True:\nprint(1)", Tests("output", runs=[OutputRun((), "1")]))
        self.assertIn("IndentationError", r.error_parts[0][0])
        self.assertIn("indented", r.tip)

    def test_python_message_shown_before_plain_english(self):
        r = check_sync('age = "5"\nprint(age + 1)', Tests("output", runs=[OutputRun((), "6")]))
        shown = "".join(text for text, _ in r.error_parts)
        python_says = 'TypeError: can only concatenate str (not "int") to str'
        self.assertIn("Traceback (most recent call last):", shown)
        self.assertIn('File "your code", line 2', shown)
        self.assertIn("print(age + 1)", shown)
        self.assertIn("How to read this", shown)
        self.assertIn('"concatenate" = join', shown)
        self.assertLess(shown.index(python_says), shown.index("How to read this"))
        self.assertLess(shown.index("How to read this"), shown.index("In simple English"))
        self.assertNotIn("<check>", shown)            # only the learner's own lines

    def test_function_error_traceback_shows_the_calls(self):
        r = check_sync('def half(n):\n    return n / 0\nprint(half(4))',
                       Tests("output", runs=[OutputRun((), "2")]))
        shown = "".join(text for text, _ in r.error_parts)
        self.assertIn("line 3 (your main program) → line 2 (half())", shown)
        self.assertIn("inside your function half()", shown)


class ReadingGuideTests(unittest.TestCase):
    def test_guide_parts(self):
        from friendly_errors import ErrorInfo, guide_text
        text = guide_text(ErrorInfo("NameError", "name 'nme' is not defined", 1), "print(nme)")
        self.assertIn("NameError: the kind of error", text)
        self.assertIn('"defined" = created', text)
        self.assertIn("In simple English: Python doesn't know what `nme` is", text)

    def test_unknown_error_type_still_guided(self):
        from friendly_errors import ErrorInfo, guide_text
        text = guide_text(ErrorInfo("WeirdError", "something odd", 3))
        self.assertIn("line 3", text)
        self.assertIn("WeirdError: the kind of error.", text)

    def test_user_traceback_matches_python(self):
        from friendly_errors import user_traceback
        code = "x = [1]\nprint(x[3])\n"
        try:
            exec(compile(code, "<your code>", "exec"), {})
        except IndexError as e:
            tb = user_traceback(e, code)
        self.assertEqual(tb.splitlines()[0], "Traceback (most recent call last):")
        self.assertEqual(tb.splitlines()[1], '  File "your code", line 2, in <module>')
        self.assertEqual(tb.splitlines()[-1], "IndexError: list index out of range")
        self.assertNotIn("test_friendly_errors", tb)


class SettingsTests(unittest.TestCase):
    def test_round_trip_and_bad_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("PYTUTOR_DATA_DIR")
            os.environ["PYTUTOR_DATA_DIR"] = tmp
            try:
                import settings
                self.assertEqual(settings.load().theme, "system")   # no file yet
                s = settings.Settings(theme="dark", code_font_size=99, text_font_size=13)
                settings.save(s.clamp())
                loaded = settings.load()
                self.assertEqual((loaded.theme, loaded.code_font_size, loaded.text_font_size),
                                 ("dark_modern", 28, 13))
                (Path(tmp) / "settings.json").write_text("{not json", encoding="utf-8")
                self.assertEqual(settings.load().theme, "system")    # broken file → defaults
            finally:
                if old is None:
                    os.environ.pop("PYTUTOR_DATA_DIR", None)
                else:
                    os.environ["PYTUTOR_DATA_DIR"] = old


if __name__ == "__main__":
    unittest.main()
