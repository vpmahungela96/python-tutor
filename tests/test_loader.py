import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from course.loader import LessonFormatError, build_pack, parse_lesson, parse_pack_meta  # noqa: E402

GOOD = '''
id = "loops-01"
title = "Loops"
unit = "Repetition"
order = 1
explanation = "Text"
[exercise]
task = "Do it"
hints = ["one", "two"]
[tests]
expected_output = "1\\n2"
'''


def problems(text):
    try:
        parse_lesson(text, "x.toml", "pack")
    except LessonFormatError as e:
        return e.problems
    return []


class LoaderTests(unittest.TestCase):
    def test_good_lesson(self):
        lesson = parse_lesson(GOOD, "x.toml", "pack")
        self.assertEqual(lesson.key, "pack:loops-01")
        self.assertEqual(lesson.tests.mode, "output")
        self.assertEqual(lesson.tests.runs[0].expected, "1\n2")
        self.assertEqual(lesson.hints, ["one", "two"])
        self.assertEqual(lesson.starter_code, "")

    def test_toml_syntax_error_has_line(self):
        p = problems('id = "a"\ntitle "oops"\n')
        self.assertEqual(len(p), 1)
        self.assertIn("line 2", p[0])

    def test_reports_all_missing_fields(self):
        p = problems('id = "a"\n[exercise]\n[tests]\nexpected_output = "x"\n')
        text = "\n".join(p)
        for field in ('"title"', '"unit"', '"order"', '"explanation"', '"task"'):
            self.assertIn(field, text)

    def test_typo_suggests_fix(self):
        p = problems(GOOD.replace("expected_output", "expected_ouput"))
        self.assertTrue(any('did you mean "expected_output"' in x for x in p), p)

    def test_bad_id(self):
        p = problems(GOOD.replace('"loops-01"', '"Loops 01"'))
        self.assertTrue(any('"id"' in x for x in p))

    def test_wrong_type(self):
        p = problems(GOOD.replace("order = 1", 'order = "first"'))
        self.assertTrue(any('"order" must be a whole number' in x for x in p))

    def test_function_tests(self):
        text = GOOD.replace('expected_output = "1\\n2"',
                            'function = "add"\ncases = [ { args = [1, 2], expect = 3 } ]')
        lesson = parse_lesson(text, "x.toml", "pack")
        self.assertEqual(lesson.tests.mode, "function")
        self.assertEqual(lesson.tests.cases[0].args, [1, 2])

    def test_output_and_function_together_rejected(self):
        text = GOOD.replace('expected_output = "1\\n2"',
                            'expected_output = "x"\nfunction = "add"\ncases = []')
        self.assertTrue(any("not both" in x for x in problems(text)))

    def test_units_follow_pack_order(self):
        meta = parse_pack_meta('id = "p"\nname = "P"\nunits = ["B", "A"]')
        l1 = parse_lesson(GOOD.replace("Repetition", "A"), "1.toml", "p")
        l2 = parse_lesson(GOOD.replace("Repetition", "B").replace("loops-01", "loops-02"), "2.toml", "p")
        l3 = parse_lesson(GOOD.replace("Repetition", "C").replace("loops-01", "loops-03"), "3.toml", "p")
        pack = build_pack(meta, [l1, l2, l3])
        self.assertEqual([u.name for u in pack.units], ["B", "A", "C"])

    def test_duplicate_ids_rejected(self):
        meta = parse_pack_meta('id = "p"\nname = "P"')
        a = parse_lesson(GOOD, "1.toml", "p")
        b = parse_lesson(GOOD, "2.toml", "p")
        with self.assertRaises(LessonFormatError):
            build_pack(meta, [a, b])


if __name__ == "__main__":
    unittest.main()
