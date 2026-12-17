"""Comparing the expected output with the learner's, line by line, and
describing the first difference in plain words."""

import re
from dataclasses import dataclass

COLUMN = 30          # width of each column in the side-by-side table


@dataclass
class Comparison:
    expected: list[str]
    got: list[str]
    first: int | None        # 1-based number of the first different line (None = same)
    hint: str                # what is different, in plain words
    column: int | None       # 0-based position of the first different character on that line


def lines_of(text: str) -> list[str]:
    """Ignore trailing spaces and blank lines at the end (like the checker)."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def _first_char_difference(a: str, b: str) -> int:
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return min(len(a), len(b))


def describe_line_difference(expected: str, got: str) -> str:
    if expected.lower() == got.lower():
        return "The capital letters are different."
    if expected.replace(" ", "") == got.replace(" ", ""):
        e_spaces, g_spaces = expected.count(" "), got.count(" ")
        if g_spaces < e_spaces:
            return "A space is missing."
        if g_spaces > e_spaces:
            return "There is an extra space."
        return "The spaces are in different places."
    if got.startswith(expected):
        return f"Your line has extra text at the end: {got[len(expected):]!r}"
    if expected.startswith(got):
        return f"Your line is missing {expected[len(got):]!r} at the end."
    if got.endswith(expected):
        return f"Your line has extra text at the start: {got[:len(got) - len(expected)]!r}"
    letters = re.compile(r"[\w\s]")
    if "".join(letters.findall(expected)) == "".join(letters.findall(got)):
        return "The punctuation is different (things like , . ! ? : or quotes)."
    e_nums, g_nums = re.findall(r"-?\d+(?:\.\d+)?", expected), re.findall(r"-?\d+(?:\.\d+)?", got)
    if e_nums != g_nums and re.sub(r"-?\d+(?:\.\d+)?", "#", expected) == re.sub(r"-?\d+(?:\.\d+)?", "#", got):
        pairs = [(e, g) for e, g in zip(e_nums, g_nums) if e != g]
        if pairs:
            return f"A number is different: expected {pairs[0][0]}, but yours is {pairs[0][1]}."
    return "This line is different."


def compare_outputs(expected_text: str, got_text: str) -> Comparison:
    expected, got = lines_of(expected_text), lines_of(got_text)
    for i, (e, g) in enumerate(zip(expected, got), 1):
        if e != g:
            return Comparison(expected, got, i, describe_line_difference(e, g), _first_char_difference(e, g))
    if len(got) < len(expected):
        n = len(got) + 1
        if not got:
            hint = "Your program didn't print anything."
        else:
            hint = (f"Your program stopped printing too early: line {n} is missing."
                    if len(expected) - len(got) == 1 else
                    f"Your program printed {len(got)} line(s), but {len(expected)} were expected.")
        return Comparison(expected, got, n, hint, None)
    if len(got) > len(expected):
        extra = len(got) - len(expected)
        hint = ("Your program printed an extra line at the end." if extra == 1 else
                f"Your program printed {extra} extra lines at the end.")
        return Comparison(expected, got, len(expected) + 1, hint, None)
    return Comparison(expected, got, None, "The output is the same.", None)


def _cell(text: str | None) -> str:
    if text is None:
        return "(nothing)".ljust(COLUMN)
    if len(text) > COLUMN:
        text = text[:COLUMN - 1] + "…"
    return text.ljust(COLUMN)


def render(c: Comparison) -> list[tuple[str, str]]:
    """(text, kind) pieces for the output panel. Kinds: output, fail, explain, info."""
    out = [("\n" + "    " + "Expected".ljust(COLUMN) + "  " + "Your program" + "\n", "info")]
    rows = max(len(c.expected), len(c.got))
    for n in range(1, rows + 1):
        e = c.expected[n - 1] if n <= len(c.expected) else None
        g = c.got[n - 1] if n <= len(c.got) else None
        same = e == g
        mark = "  " if same else "✗ "
        text = f"{mark}{n:<2}{_cell(e)}  {_cell(g).rstrip()}\n"
        out.append((text, "output" if same else "fail"))
    if c.first is not None:
        out.append((f"\nLine {c.first}: {c.hint}\n", "explain"))
        e = c.expected[c.first - 1] if c.first <= len(c.expected) else None
        g = c.got[c.first - 1] if c.first <= len(c.got) else None
        if e is not None and g is not None:
            show_spaces = "space" in c.hint
            vis = (lambda s: s.replace(" ", "·")) if show_spaces else (lambda s: s)
            out.append((f"    expected:  {vis(e)}\n", "output"))
            out.append((f"    yours:     {vis(g)}\n", "output"))
            if c.column is not None:
                out.append(("               " + " " * c.column + "^ here\n", "fail"))
            if show_spaces:
                out.append(("    (spaces are shown as ·)\n", "info"))
    return out


def plain_text(c: Comparison) -> str:
    """A short version for tools and logs."""
    if c.first is None:
        return "The output is the same."
    e = c.expected[c.first - 1] if c.first <= len(c.expected) else "(nothing)"
    g = c.got[c.first - 1] if c.first <= len(c.got) else "(nothing)"
    return f"Line {c.first} is different. {c.hint}\n    expected:  {e}\n    yours:     {g}"
