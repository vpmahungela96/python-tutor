"""Every lesson shipped with the app must work: for every version of the
exercise, the solution passes the tests and the starter code does not."""

import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from course.loader import load_pack_dir  # noqa: E402
from course.verify import verify_lesson  # noqa: E402

PACK_DIRS = [d for d in (ROOT / "lessons").iterdir() if (d / "pack.toml").exists()]
PACK_DIRS += [d for d in (ROOT / "examples").iterdir() if (d / "pack.toml").exists()]


def all_versions():
    for folder in PACK_DIRS:
        for base in load_pack_dir(folder).lessons:
            for i in range(base.variant_count):
                yield f"{base.key} v{i + 1}", base.variant(i)


def verify(item):
    name, lesson = item
    if lesson.kind != "quiz" and not lesson.hints:
        return name, "no hints"
    if lesson.kind == "quiz" and not all(q.explain for q in lesson.questions):
        return name, "every quiz question should explain its answer"
    # A long limit: this test is about whether lessons are right, not about
    # how fast this computer is.
    return name, verify_lesson(lesson, time_limit_s=90)


class ContentTests(unittest.TestCase):
    def test_all_lessons(self):
        items = list(all_versions())
        self.assertGreater(len(items), 0)
        with ThreadPoolExecutor(max_workers=4) as pool:  # each check is its own process
            results = list(pool.map(verify, items))
        for name, problem in results:
            with self.subTest(lesson=name):
                self.assertIsNone(problem)

    def test_core_course_size(self):
        core = load_pack_dir(ROOT / "lessons" / "core")
        self.assertEqual([u.name for u in core.units],
                         ["First steps", "Decisions", "Repetition", "Collections", "Functions",
                          "Working with text", "Handling errors", "More tools",
                          "Files", "Classes and objects", "Final project"])
        self.assertGreaterEqual(len(core.lessons), 103)


if __name__ == "__main__":
    unittest.main()
