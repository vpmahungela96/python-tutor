import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from checker import check_sync  # noqa: E402
from course.models import FunctionCase, OutputRun, Tests  # noqa: E402


def output_tests(expected, inputs=()):
    return Tests("output", runs=[OutputRun(tuple(inputs), expected)])


ADD = Tests("function", function="add",
            cases=[FunctionCase([2, 3], 5), FunctionCase([0.1, 0.2], 0.3)])



def shown(result) -> str:
    """Everything the output panel shows about the error."""
    return "".join(text for text, _ in result.error_parts)

class OutputCheckTests(unittest.TestCase):
    def test_pass(self):
        self.assertTrue(check_sync('print("hi")', output_tests("hi")).passed)

    def test_trailing_space_ignored(self):
        self.assertTrue(check_sync('print("hi  ")\nprint()', output_tests("hi")).passed)

    def test_wrong_output_explains_difference(self):
        r = check_sync('print("Hello")', output_tests("Hello, world!"))
        self.assertFalse(r.passed)
        self.assertIn("Line 1 is different", r.details[0])

    def test_input_is_echoed_like_terminal(self):
        code = 'n = input("Name? ")\nprint("Hi " + n)'
        self.assertTrue(check_sync(code, output_tests("Name? Ana\nHi Ana", ["Ana"])).passed)

    def test_too_few_inputs(self):
        r = check_sync('input()\ninput()', output_tests("", ["only one"]))
        self.assertFalse(r.passed)
        self.assertIn("more input", shown(r))

    def test_runtime_error_has_line(self):
        r = check_sync('x = 1\nprint(y)', output_tests("1"))
        self.assertFalse(r.passed)
        self.assertIn("NameError", shown(r))
        self.assertIn("line 2", shown(r))

    def test_syntax_error(self):
        r = check_sync('print("hi"', output_tests("hi"))
        self.assertFalse(r.passed)
        self.assertIn("SyntaxError", shown(r))

    def test_endless_loop(self):
        r = check_sync("while True:\n    pass", output_tests("x"), time_limit_s=2)
        self.assertFalse(r.passed)
        self.assertIn("too long", r.summary)

    def test_faking_the_marker_does_not_pass(self):
        code = 'print("@@PYTUTOR-RESULT-0000@@{\\"runs\\": []}")'
        self.assertFalse(check_sync(code, output_tests("expected")).passed)


class FunctionCheckTests(unittest.TestCase):
    def test_pass_with_float_tolerance(self):
        self.assertTrue(check_sync("def add(a, b):\n    return a + b", ADD).passed)

    def test_wrong_result(self):
        r = check_sync("def add(a, b):\n    return a - b", ADD)
        self.assertFalse(r.passed)
        self.assertIn("add(2, 3) should return 5, but it returned -1.", r.details)

    def test_missing_function(self):
        r = check_sync("def plus(a, b):\n    return a + b", ADD)
        self.assertIn('"add"', r.summary)

    def test_error_inside_function(self):
        r = check_sync("def add(a, b):\n    return a / 0", ADD)
        self.assertIn("ZeroDivisionError", r.details[0])

    def test_bool_is_not_int(self):
        t = Tests("function", function="f", cases=[FunctionCase([], 1)])
        self.assertFalse(check_sync("def f():\n    return True", t).passed)

    def test_tuple_matches_list(self):
        t = Tests("function", function="f", cases=[FunctionCase([], [1, 2])])
        self.assertTrue(check_sync("def f():\n    return (1, 2)", t).passed)


if __name__ == "__main__":
    unittest.main()
