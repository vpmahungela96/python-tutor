"""Data classes describing lessons and lesson packs."""

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class OutputRun:
    """Run the program once with these inputs and compare what it prints."""
    inputs: tuple[str, ...]
    expected: str


@dataclass(frozen=True)
class FunctionCase:
    """Call the learner's function with args and compare the return value."""
    args: list
    expect: Any


@dataclass(frozen=True)
class Tests:
    mode: str                                   # "output" or "function"
    runs: list[OutputRun] = field(default_factory=list)
    function: str | None = None
    cases: list[FunctionCase] = field(default_factory=list)
    must_use: tuple[str, ...] = ()              # techniques the code must use, e.g. ("for",)


@dataclass(frozen=True)
class QuizQuestion:
    question: str           # Markdown; may contain a code block
    choices: list[str]
    answer: int             # index into choices (0-based; files use 1-based)
    explain: str = ""       # shown after answering


# What the learner does in each kind of exercise.
KINDS = {
    "code": "Write code",
    "fix": "Fix the bug",
    "predict": "Predict the output",
    "order": "Put the lines in order",
    "quiz": "Quiz",
}


@dataclass(eq=False)
class Lesson:
    pack_id: str
    id: str
    title: str
    unit: str
    order: int
    explanation: str
    task: str
    starter_code: str
    hints: list[str]
    tests: Tests | None                         # None only for quizzes
    solution: str | None
    source: str                                 # file it came from, for error messages
    kind: str = "code"                          # one of KINDS
    # predict: the program to read is starter_code. order: lines come from solution.
    questions: list[QuizQuestion] = field(default_factory=list)
    # Versions of the exercise from [[variants]]: each is a dict of the
    # fields above that change (task, starter_code, tests, ...).
    variant_contents: list[dict] = field(default_factory=list)
    variant_index: int = 0

    @property
    def key(self) -> str:
        """Unique across all packs; used to store progress."""
        return f"{self.pack_id}:{self.id}"

    @property
    def kind_label(self) -> str:
        return KINDS.get(self.kind, "Exercise")

    def order_lines(self) -> list[str]:
        """For "order" exercises: the solution's non-blank lines."""
        return [line.rstrip() for line in (self.solution or "").splitlines() if line.strip()]

    @property
    def variant_count(self) -> int:
        return max(1, len(self.variant_contents))

    def variant(self, index: int) -> "Lesson":
        """This lesson with version `index` of the exercise filled in."""
        if not self.variant_contents:
            return self
        index %= len(self.variant_contents)
        return replace(self, variant_index=index, **self.variant_contents[index])


@dataclass(eq=False)
class Unit:
    name: str
    lessons: list[Lesson]


@dataclass(eq=False)
class Pack:
    id: str
    name: str
    author: str
    version: str
    description: str
    units: list[Unit]
    builtin: bool = False
    path: Path | None = None

    @property
    def lessons(self) -> list[Lesson]:
        """All lessons in learning order."""
        return [lesson for unit in self.units for lesson in unit.lessons]
