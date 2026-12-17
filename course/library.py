"""All lesson packs available to the learner: the built-in course plus imports."""

from pathlib import Path

from .loader import LessonFormatError, load_pack_dir
from .models import Lesson, Pack
from .packs import MY_LESSONS_ID


class Library:
    def __init__(self, builtin_dir: Path, packs_dir: Path):
        self.builtin_dir = builtin_dir
        self.packs_dir = packs_dir
        self.packs: list[Pack] = []
        self.errors: list[str] = []     # packs that failed to load
        self._lessons: dict[str, Lesson] = {}
        self._packs: dict[str, Pack] = {}

    def reload(self) -> None:
        self.errors = []
        builtin = self._load_all(self.builtin_dir, builtin=True)
        imported = self._load_all(self.packs_dir, builtin=False)
        taken = {p.id for p in builtin}
        imported = [p for p in imported if p.id not in taken]
        # Built-in course first, then imports A-Z, "My lessons" last.
        imported.sort(key=lambda p: (p.id == MY_LESSONS_ID, p.name.lower()))
        self.packs = builtin + imported
        self._packs = {p.id: p for p in self.packs}
        self._lessons = {l.key: l for p in self.packs for l in p.lessons}

    def _load_all(self, folder: Path, builtin: bool) -> list[Pack]:
        packs = []
        if not folder.is_dir():
            return packs
        for sub in sorted(folder.iterdir()):
            if not sub.is_dir() or sub.name.startswith(".") or not (sub / "pack.toml").exists():
                continue
            try:
                packs.append(load_pack_dir(sub, builtin=builtin))
            except LessonFormatError as e:
                label = "Built-in course" if builtin else "Lesson pack"
                self.errors.append(f'{label} "{sub.name}" could not be loaded:\n' + "\n".join(e.problems[:5]))
        return packs

    # ----- lookups ----------------------------------------------------

    def find(self, key: str | None) -> Lesson | None:
        return self._lessons.get(key) if key else None

    def pack(self, pack_id: str) -> Pack | None:
        return self._packs.get(pack_id)

    def total_lessons(self) -> int:
        return len(self._lessons)

    def _neighbour(self, lesson: Lesson, step: int) -> Lesson | None:
        seq = self._packs[lesson.pack_id].lessons
        keys = [l.key for l in seq]
        i = keys.index(lesson.key) + step
        return seq[i] if 0 <= i < len(seq) else None

    def next_lesson(self, lesson: Lesson) -> Lesson | None:
        return self._neighbour(lesson, +1)

    def previous_lesson(self, lesson: Lesson) -> Lesson | None:
        return self._neighbour(lesson, -1)

    def position(self, lesson: Lesson) -> tuple[int, int]:
        seq = self._packs[lesson.pack_id].lessons
        return [l.key for l in seq].index(lesson.key) + 1, len(seq)

    # ----- unlocking --------------------------------------------------

    def is_unlocked(self, lesson: Lesson, passed: set[str]) -> bool:
        """The first lesson of a pack is open; each next one opens when the
        one before it is passed."""
        if lesson.key in passed:
            return True
        prev = self.previous_lesson(lesson)
        return prev is None or prev.key in passed

    def continue_lesson(self, last_key: str | None, passed: set[str]) -> Lesson | None:
        """Where the Continue button goes: the next unfinished lesson in the
        pack the learner was last working on."""
        last = self.find(last_key)
        packs = self.packs
        if last is not None:
            current = self._packs[last.pack_id]
            packs = [current] + [p for p in self.packs if p is not current]
        for pack in packs:
            for lesson in pack.lessons:
                if lesson.key not in passed and self.is_unlocked(lesson, passed):
                    return lesson
        return last
