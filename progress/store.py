"""Saves the learner's progress in a small SQLite database file."""

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS progress (
    lesson_key  TEXT PRIMARY KEY,          -- "pack-id:lesson-id"
    passed      INTEGER NOT NULL DEFAULT 0,
    attempts    INTEGER NOT NULL DEFAULT 0,
    hints_used  INTEGER NOT NULL DEFAULT 0,
    saved_code  TEXT,
    passed_at   TEXT,
    updated_at  TEXT
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS activity (       -- one row per day the learner checked something
    day     TEXT PRIMARY KEY,               -- "2026-12-17"
    checks  INTEGER NOT NULL DEFAULT 0,
    passes  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS review (         -- spaced practice ("Leitner boxes")
    lesson_key  TEXT PRIMARY KEY,
    box         INTEGER NOT NULL DEFAULT 1,
    due         TEXT NOT NULL               -- day it should be practised again
);
"""

# Days until the next practice, by box. Right first time moves a lesson up
# a box; a miss sends it back to box 1.
REVIEW_DAYS = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30}
MAX_BOX = max(REVIEW_DAYS)


@dataclass
class LessonProgress:
    passed: bool = False
    attempts: int = 0
    hints_used: int = 0
    saved_code: str | None = None
    variant: int = 0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class ProgressStore:
    def __init__(self, path: Path | str):
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript(SCHEMA)
            # Upgrade databases created before exercise versions existed.
            columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(progress)")}
            if "variant" not in columns:
                self.conn.execute("ALTER TABLE progress ADD COLUMN variant INTEGER NOT NULL DEFAULT 0")
            if "helped" not in columns:   # looked at the solution before passing
                self.conn.execute("ALTER TABLE progress ADD COLUMN helped INTEGER NOT NULL DEFAULT 0")

    def close(self) -> None:
        self.conn.close()

    def _ensure(self, key: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO progress (lesson_key) VALUES (?)", (key,))

    def get(self, key: str) -> LessonProgress:
        row = self.conn.execute("SELECT * FROM progress WHERE lesson_key = ?", (key,)).fetchone()
        if row is None:
            return LessonProgress()
        return LessonProgress(bool(row["passed"]), row["attempts"], row["hints_used"],
                              row["saved_code"], row["variant"])

    def set_variant(self, key: str, variant: int, starter_code: str) -> None:
        """Switch to another version of the exercise, starting from its starter code."""
        with self.conn:
            self._ensure(key)
            self.conn.execute(
                "UPDATE progress SET variant = ?, saved_code = ?, updated_at = ? WHERE lesson_key = ?",
                (variant, starter_code, _now(), key))

    def record_check(self, key: str, passed: bool, code: str, today: date | None = None) -> None:
        now = _now()
        today = today or date.today()
        with self.conn:
            self._ensure(key)
            self.conn.execute("INSERT OR IGNORE INTO activity (day) VALUES (?)", (today.isoformat(),))
            self.conn.execute("UPDATE activity SET checks = checks + 1, passes = passes + ? WHERE day = ?",
                              (int(passed), today.isoformat()))
            if passed:   # first time passed: practise it again tomorrow
                self.conn.execute("INSERT OR IGNORE INTO review (lesson_key, box, due) VALUES (?, 1, ?)",
                                  (key, (today + timedelta(days=REVIEW_DAYS[1])).isoformat()))
            self.conn.execute(
                """UPDATE progress SET
                       attempts = attempts + 1,
                       saved_code = ?,
                       passed = MAX(passed, ?),
                       passed_at = CASE WHEN ? AND passed_at IS NULL THEN ? ELSE passed_at END,
                       updated_at = ?
                   WHERE lesson_key = ?""",
                (code, int(passed), int(passed), now, now, key))

    def save_code(self, key: str, code: str) -> None:
        with self.conn:
            self._ensure(key)
            self.conn.execute("UPDATE progress SET saved_code = ?, updated_at = ? WHERE lesson_key = ?",
                              (code, _now(), key))

    def set_hints_used(self, key: str, count: int) -> None:
        with self.conn:
            self._ensure(key)
            self.conn.execute("UPDATE progress SET hints_used = MAX(hints_used, ?) WHERE lesson_key = ?",
                              (count, key))

    def mark_helped(self, key: str) -> None:
        """The learner looked at the solution before solving it themselves."""
        with self.conn:
            self._ensure(key)
            self.conn.execute("UPDATE progress SET helped = 1 WHERE lesson_key = ? AND passed = 0", (key,))

    def helped_keys(self) -> set[str]:
        rows = self.conn.execute("SELECT lesson_key FROM progress WHERE helped = 1 AND passed = 1")
        return {r["lesson_key"] for r in rows}

    def passed_keys(self) -> set[str]:
        rows = self.conn.execute("SELECT lesson_key FROM progress WHERE passed = 1")
        return {r["lesson_key"] for r in rows}

    def set_last_lesson(self, key: str) -> None:
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_lesson', ?)", (key,))

    def last_lesson(self) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key = 'last_lesson'").fetchone()
        return row["value"] if row else None

    # ----- practice (spaced review) -------------------------------------

    def due_for_review(self, today: date | None = None) -> list[str]:
        """Passed lessons whose practice day has come, most overdue first.
        Lessons passed before practice existed count as due."""
        today = (today or date.today()).isoformat()
        rows = self.conn.execute(
            """SELECT p.lesson_key, COALESCE(r.due, '') AS due FROM progress p
               LEFT JOIN review r ON r.lesson_key = p.lesson_key
               WHERE p.passed = 1 AND COALESCE(r.due, '') <= ?
               ORDER BY due, p.passed_at""", (today,))
        return [r["lesson_key"] for r in rows]

    def least_recently_practised(self) -> list[str]:
        """All passed lessons, the ones practised longest ago first."""
        rows = self.conn.execute(
            """SELECT p.lesson_key FROM progress p LEFT JOIN review r ON r.lesson_key = p.lesson_key
               WHERE p.passed = 1 ORDER BY COALESCE(r.due, ''), p.passed_at""")
        return [r["lesson_key"] for r in rows]

    def record_practice(self, key: str, right_first_time: bool, today: date | None = None) -> int:
        """Move the lesson up a box (or back to box 1). Returns days until next practice."""
        today = today or date.today()
        row = self.conn.execute("SELECT box FROM review WHERE lesson_key = ?", (key,)).fetchone()
        box = row["box"] if row else 1
        box = min(box + 1, MAX_BOX) if right_first_time else 1
        days = REVIEW_DAYS[box]
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO review (lesson_key, box, due) VALUES (?, ?, ?)",
                              (key, box, (today + timedelta(days=days)).isoformat()))
            if right_first_time:   # solved alone now: no longer "with help"
                self.conn.execute("UPDATE progress SET helped = 0 WHERE lesson_key = ?", (key,))
        return days

    # ----- streaks and stats ----------------------------------------------

    def _active_days(self) -> set[date]:
        rows = self.conn.execute("SELECT day FROM activity WHERE passes > 0")
        return {date.fromisoformat(r["day"]) for r in rows}

    def streak(self, today: date | None = None) -> int:
        """Days in a row with at least one exercise solved. Today counts once
        something is solved; until then the streak from yesterday still stands."""
        today = today or date.today()
        days = self._active_days()
        day = today if today in days else today - timedelta(days=1)
        count = 0
        while day in days:
            count += 1
            day -= timedelta(days=1)
        return count

    def solved_today(self, today: date | None = None) -> int:
        today = today or date.today()
        row = self.conn.execute("SELECT passes FROM activity WHERE day = ?", (today.isoformat(),)).fetchone()
        return row["passes"] if row else 0

    def lessons_completed_since(self, since: date) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS n FROM progress WHERE passed = 1 AND passed_at >= ?",
                                (since.isoformat(),)).fetchone()
        return row["n"]
