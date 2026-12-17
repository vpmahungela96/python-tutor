"""Checks that a lesson's exercise actually works (used by tools and tests).

- code / fix: the solution passes the tests and the starter code doesn't.
- predict:    the program really prints the expected output.
- order:      the solution (the lines in the right order) passes the tests.
- quiz:       nothing to run.
"""

from checker import check_sync

from .models import Lesson


def verify_lesson(lesson: Lesson, time_limit_s: float = 20) -> str | None:
    """Returns a description of the problem, or None if the exercise works."""
    if lesson.kind == "quiz":
        return None
    if lesson.kind == "predict":
        result = check_sync(lesson.starter_code, lesson.tests, time_limit_s=time_limit_s)
        if not result.passed:
            return f"the program doesn't print the expected output: {result.summary} {result.details}"
        return None
    if lesson.solution is None:
        return "no solution given, so it can't be verified"
    good = check_sync(lesson.solution, lesson.tests, time_limit_s=time_limit_s)
    if not good.passed:
        return f"the solution fails: {good.summary} {good.details}"
    if lesson.kind in ("code", "fix"):
        if check_sync(lesson.starter_code, lesson.tests, time_limit_s=time_limit_s).passed:
            return "the starter code already passes the tests"
    return None
