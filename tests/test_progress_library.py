import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from course.library import Library  # noqa: E402
from progress import ProgressStore  # noqa: E402


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = ProgressStore(Path(self._tmp.name) / "p.db")

    def tearDown(self):
        self.store.close()
        self._tmp.cleanup()

    def test_record_and_read(self):
        self.store.record_check("core:a", False, "x = 1")
        self.store.record_check("core:a", True, "x = 2")
        self.store.record_check("core:a", False, "x = 3")  # a later failure keeps "passed"
        p = self.store.get("core:a")
        self.assertTrue(p.passed)
        self.assertEqual(p.attempts, 3)
        self.assertEqual(p.saved_code, "x = 3")
        self.assertEqual(self.store.passed_keys(), {"core:a"})

    def test_hints_never_go_down(self):
        self.store.set_hints_used("core:a", 2)
        self.store.set_hints_used("core:a", 1)
        self.assertEqual(self.store.get("core:a").hints_used, 2)

    def test_last_lesson(self):
        self.assertIsNone(self.store.last_lesson())
        self.store.set_last_lesson("core:b")
        self.assertEqual(self.store.last_lesson(), "core:b")


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.lib = Library(ROOT / "lessons", Path(self._tmp.name))
        self.lib.reload()
        self.seq = self.lib.pack("core").lessons

    def tearDown(self):
        self._tmp.cleanup()

    def test_continue_skips_done_lessons_in_any_order(self):
        # Lessons can be done in any order: Continue goes to the first one not done yet.
        self.assertIs(self.lib.continue_lesson(None, {self.seq[1].key}), self.seq[0])
        done = {self.seq[0].key, self.seq[2].key}
        self.assertIs(self.lib.continue_lesson(self.seq[2].key, done), self.seq[1])

    def test_continue(self):
        self.assertIs(self.lib.continue_lesson(None, set()), self.seq[0])
        self.assertIs(self.lib.continue_lesson(self.seq[0].key, {self.seq[0].key}), self.seq[1])
        # The whole course done: on to the next pack (the 60-day plan), then nothing new.
        course_done = {l.key for l in self.seq}
        nxt = self.lib.continue_lesson(self.seq[-1].key, course_done)
        self.assertEqual(nxt.pack_id, "sixty-day")
        everything = {l.key for p in self.lib.packs for l in p.lessons}
        self.assertIs(self.lib.continue_lesson(self.seq[-1].key, everything), self.seq[-1])

    def test_next_and_position(self):
        self.assertIs(self.lib.next_lesson(self.seq[0]), self.seq[1])
        self.assertIsNone(self.lib.next_lesson(self.seq[-1]))
        self.assertEqual(self.lib.position(self.seq[1]), (2, len(self.seq)))


if __name__ == "__main__":
    unittest.main()
