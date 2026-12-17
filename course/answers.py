"""Checking answers that don't need code to run: predictions and quizzes.
Also shuffling lines for "order" exercises."""

import random


def normalize_output(text: str) -> list[str]:
    """Lines without trailing spaces, without blank lines at the start or end."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def check_prediction(guess: str, expected: str) -> tuple[bool, int | None]:
    """(right?, number of the first line that differs, 1-based)."""
    got, want = normalize_output(guess), normalize_output(expected)
    if got == want:
        return True, None
    for i, (a, b) in enumerate(zip(got, want), 1):
        if a != b:
            return False, i
    return False, min(len(got), len(want)) + 1


def check_quiz(questions, picks: list) -> list[bool]:
    """picks[i] is the chosen choice index for question i, or None."""
    return [i < len(picks) and picks[i] == q.answer for i, q in enumerate(questions)]


def shuffle_lines(lines: list[str], rng: random.Random | None = None) -> list[str]:
    """Shuffle so the lines are never already in the right order."""
    rng = rng or random.Random()
    if len(set(lines)) < 2:
        return list(lines)
    for _ in range(50):
        mixed = lines[:]
        rng.shuffle(mixed)
        if mixed != lines:
            return mixed
    return lines[1:] + lines[:1]
