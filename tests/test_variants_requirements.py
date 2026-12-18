import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from checker import check_sync  # noqa: E402
from course.loader import LessonFormatError, parse_lesson  # noqa: E402
from course.models import OutputRun, Tests  # noqa: E402
from course.requirements import missing_requirements  # noqa: E402
from progress import ProgressStore  # noqa: E402

VARIANT_LESSON = '''
id = "v"
title = "V"
unit = "U"
order = 1
explanation = "Count to {{n}}"
[exercise]
task = "Print 1 to {{n}}"
starter_code = "limit = {{n}}"
hints = ["range(1, {{n}} + 1)"]
[tests]
expected_output = "{{out}}"
[[variants]]
n = 2
out = "1\\n2"
[[variants]]
n = 3
out = "1\\n2\\n3"
'''

FUNCTION_VARIANTS = '''
id = "f"
title = "F"
unit = "U"
order = 1
explanation = "x"
[exercise]
task = "times {{k}}"
[tests]
function = "times"
cases = [ { args = ["{{x}}"], expect = "{{y}}" }, { args = ["{{x}}"], expect = "got {{y}}" } ]
[[variants]]
k = 2
x = 5
y = 10
'''


def problems(text):
    try:
        parse_lesson(text, "x.toml", "p")
    except LessonFormatError as e:
        return e.problems
    return []


class VariantTests(unittest.TestCase):
    def test_variants_fill_every_field(self):
        lesson = parse_lesson(VARIANT_LESSON, "x.toml", "p")
        self.assertEqual(lesson.variant_count, 2)
        v2 = lesson.variant(1)
        self.assertEqual(v2.task, "Print 1 to 3")
        self.assertEqual(v2.starter_code, "limit = 3")
        self.assertEqual(v2.explanation, "Count to 3")
        self.assertEqual(v2.hints, ["range(1, 3 + 1)"])
        self.assertEqual(v2.tests.runs[0].expected, "1\n2\n3")
        self.assertEqual(v2.key, lesson.key)       # progress is shared across versions
        self.assertEqual(lesson.task, "Print 1 to 2")  # the plain lesson is version 1

    def test_variant_index_wraps(self):
        lesson = parse_lesson(VARIANT_LESSON, "x.toml", "p")
        self.assertEqual(lesson.variant(2).variant_index, 0)

    def test_typed_values_in_cases(self):
        lesson = parse_lesson(FUNCTION_VARIANTS, "x.toml", "p")
        case1, case2 = lesson.tests.cases
        self.assertEqual(case1.args, [5])          # still a number
        self.assertEqual(case1.expect, 10)
        self.assertEqual(case2.expect, "got 10")   # embedded → text

    def test_no_variants_leaves_braces_alone(self):
        text = VARIANT_LESSON.split("[[variants]]")[0].replace('"{{out}}"', '"{{x}}"')
        lesson = parse_lesson(text, "x.toml", "p")
        self.assertEqual(lesson.task, "Print 1 to {{n}}")
        self.assertEqual(lesson.variant_count, 1)

    def test_unknown_placeholder_reported(self):
        p = problems(VARIANT_LESSON.replace('task = "Print 1 to {{n}}"', 'task = "{{oops}}"'))
        self.assertTrue(any("{{oops}}" in x for x in p), p)

    def test_variants_must_share_names(self):
        p = problems(VARIANT_LESSON.replace('n = 3\nout', 'm = 3\nout'))
        self.assertTrue(any("same names" in x for x in p), p)

    def test_progress_remembers_variant(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ProgressStore(Path(tmp) / "p.db")
            store.set_variant("p:v", 2, "starter")
            got = store.get("p:v")
            store.close()
        self.assertEqual((got.variant, got.saved_code), (2, "starter"))


class RequirementTests(unittest.TestCase):
    def test_structures(self):
        code = "for i in range(3):\n    print(f'{i}')"
        self.assertEqual(missing_requirements(code, ["for", "fstring", "range"]), [])
        self.assertEqual(missing_requirements("print(1)", ["while"]), ["a while loop"])

    def test_try_raise_comprehension(self):
        code = "try:\n    x = [n * 2 for n in range(3)]\nexcept ValueError:\n    raise\n"
        self.assertEqual(missing_requirements(code, ["try", "raise", "comprehension"]), [])
        self.assertEqual(missing_requirements("assert 1 + 1 == 2", ["assert"]), [])
        self.assertEqual(missing_requirements("x = list(range(3))", ["try", "comprehension"]),
                         ["try / except", "a list comprehension ([... for ... in ...])"])

    def test_method_calls(self):
        self.assertEqual(missing_requirements("x = []\nx.append(1)", ["append"]), [])
        self.assertEqual(missing_requirements("x = 'A'.upper()", ["lower"]), ["lower()"])

    def test_checker_blocks_shortcut(self):
        tests = Tests("output", runs=[OutputRun((), "1\n2\n3")], must_use=("for",))
        shortcut = check_sync('print(1)\nprint(2)\nprint(3)', tests)
        self.assertFalse(shortcut.passed)
        self.assertIn("a for loop", shortcut.summary)
        self.assertTrue(check_sync("for n in range(1, 4):\n    print(n)", tests).passed)

    def test_bad_requirement_rejected(self):
        p = problems(VARIANT_LESSON.replace('expected_output = "{{out}}"',
                                            'expected_output = "{{out}}"\nmust_use = ["for loop"]'))
        self.assertTrue(any("must_use" in x for x in p), p)


if __name__ == "__main__":
    unittest.main()
