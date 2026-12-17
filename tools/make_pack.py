"""Check a lesson folder and pack it into a .pypack file.

Usage:
    python tools/make_pack.py examples/loops_extra
    python tools/make_pack.py my_folder my_pack.pypack

Every exercise is also tried out: a solution must pass the tests and the
starter code must NOT pass (otherwise the exercise is already solved); a
"predict" program must really print its expected output.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from course.loader import LessonFormatError  # noqa: E402
from course.packs import make_pack  # noqa: E402
from course.verify import verify_lesson  # noqa: E402


def main() -> int:
    if len(sys.argv) not in (2, 3):
        print(__doc__)
        return 2
    folder = Path(sys.argv[1])
    output = Path(sys.argv[2]) if len(sys.argv) == 3 else folder.with_suffix(".pypack")
    try:
        pack = make_pack(folder, output)
    except LessonFormatError as e:
        print("The pack has problems:")
        for problem in e.problems:
            print("  -", problem)
        return 1

    failures = 0
    for base in pack.lessons:
        for i in range(base.variant_count):
            lesson = base.variant(i)
            name = lesson.id + (f" (version {i + 1})" if base.variant_count > 1 else "")
            if lesson.solution is None and lesson.kind in ("code", "fix"):
                print(f"  ?  {name}: no solution given, not verified")
                continue
            problem = verify_lesson(lesson)
            if problem is None:
                print(f"  ok {name}")
            else:
                failures += 1
                print(f"  X  {name}: {problem}")
    if failures:
        output.unlink(missing_ok=True)
        print(f"{failures} lesson(s) need fixing; no pack was written.")
        return 1
    print(f'Wrote {output} ("{pack.name}", {len(pack.lessons)} lessons)')
    return 0


if __name__ == "__main__":
    sys.exit(main())
