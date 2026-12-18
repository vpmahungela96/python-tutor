"""Reads lesson (.toml) files and pack folders, with clear error messages.

Every problem found is collected, so a lesson author sees all mistakes at
once instead of fixing them one by one.
"""

import difflib
import re
import tomllib
from dataclasses import replace
from pathlib import Path

from .models import KINDS, FunctionCase, Lesson, OutputRun, Pack, QuizQuestion, Tests, Unit
from .requirements import is_valid_requirement

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
ID_RULE = 'may only use lowercase letters, digits, "-" and "_" (for example "loops-01")'

LESSON_FIELDS = {"id", "title", "unit", "order", "type", "explanation", "exercise", "tests",
                 "variants", "questions"}
EXERCISE_FIELDS = {"task", "starter_code", "code", "hints", "solution"}
QUESTION_FIELDS = {"question", "choices", "answer", "explain"}
MAX_ORDER_LINES = 25
TESTS_FIELDS = {"expected_output", "inputs", "runs", "function", "cases", "must_use"}
RUN_FIELDS = {"inputs", "expected_output"}
CASE_FIELDS = {"args", "expect"}
PACK_FIELDS = {"id", "name", "author", "version", "description", "units"}

TYPE_NAMES = {str: "text", int: "a whole number", list: "a list", dict: "a table"}


class LessonFormatError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = list(problems)


class _Problems:
    def __init__(self, source: str):
        self.source = source
        self.items: list[str] = []

    def add(self, message: str) -> None:
        self.items.append(f"{self.source}: {message}")

    def unknown(self, data: dict, allowed: set, where: str | None) -> None:
        for key in data:
            if key not in allowed:
                place = f" in [{where}]" if where else ""
                close = difflib.get_close_matches(key, allowed, n=1)
                hint = f' (did you mean "{close[0]}"?)' if close else ""
                self.add(f'unknown field "{key}"{place}{hint}')


def _field(p: _Problems, data: dict, key: str, typ: type, where: str | None,
           required: bool = True, default=None):
    label = f'"{key}"' + (f" in [{where}]" if where else "")
    if key not in data:
        if required:
            p.add(f"missing {label}")
        return default
    value = data[key]
    if not isinstance(value, typ) or (typ is int and isinstance(value, bool)):
        p.add(f"{label} must be {TYPE_NAMES[typ]}")
        return default
    return value


def _section(p: _Problems, data: dict, name: str) -> dict:
    if name not in data:
        p.add(f"missing the [{name}] section")
        return {}
    if not isinstance(data[name], dict):
        p.add(f"[{name}] must be a section (a table)")
        return {}
    return data[name]


def _parse_toml(text: str, source: str) -> dict:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise LessonFormatError([f"{source}: {e}"]) from None


# ----- lessons ------------------------------------------------------------

def parse_lesson(text: str, source: str, pack_id: str) -> Lesson:
    data = _parse_toml(text, source)
    p = _Problems(source)
    p.unknown(data, LESSON_FIELDS, None)

    lesson_id = _field(p, data, "id", str, None)
    if lesson_id is not None and not ID_RE.match(lesson_id):
        p.add(f'"id" {ID_RULE}')
    title = _field(p, data, "title", str, None)
    unit = _field(p, data, "unit", str, None)
    order = _field(p, data, "order", int, None, default=0)
    kind = _field(p, data, "type", str, None, required=False, default="code")
    if kind not in KINDS:
        close = difflib.get_close_matches(kind, KINDS, n=1)
        hint = f' (did you mean "{close[0]}"?)' if close else ""
        p.add(f'"type" must be one of: {", ".join(KINDS)}{hint}')
        kind = "code"

    variants = _parse_variants(p, data)
    contents = []
    for i, values in enumerate(variants or [None]):
        if values is None:
            filled = data          # no variants: text is used exactly as written
        else:
            missing: set[str] = set()
            filled = _apply_variant(data, values, missing)
            if missing:
                names = ", ".join("{{" + m + "}}" for m in sorted(missing))
                p.add(f"variant {i + 1} has no value for {names}")
        before = len(p.items)
        contents.append(_parse_content(p, filled, kind))
        if i > 0:  # don't repeat the same problem for every variant
            new = p.items[before:]
            del p.items[before:]
            p.items += [x for x in new if x not in p.items]

    if p.items:
        raise LessonFormatError(p.items)
    return Lesson(pack_id=pack_id, id=lesson_id, title=title, unit=unit, order=order, kind=kind,
                  source=source, variant_contents=contents if variants else [], **contents[0])


def _parse_content(p: _Problems, data: dict, kind: str = "code") -> dict:
    """The parts of a lesson that can change between variants."""
    explanation = _field(p, data, "explanation", str, None, default="")
    if kind == "quiz":
        return _parse_quiz(p, data, explanation)
    if "questions" in data:
        p.add('[[questions]] are only used in lessons with  type = "quiz"')

    ex = _section(p, data, "exercise")
    p.unknown(ex, EXERCISE_FIELDS, "exercise")
    task = _field(p, ex, "task", str, "exercise", default="")
    starter = _field(p, ex, "starter_code", str, "exercise", required=(kind == "fix"), default="")
    solution = _field(p, ex, "solution", str, "exercise", required=(kind == "order"))
    hints = _field(p, ex, "hints", list, "exercise", required=False, default=[])
    if any(not isinstance(h, str) for h in hints):
        p.add('"hints" in [exercise] must be a list of text, e.g. ["first hint", "second hint"]')
        hints = []

    if kind == "predict":
        if "starter_code" in ex:
            p.add('predict exercises use "code" in [exercise] (the program to read), not "starter_code"')
        starter = _field(p, ex, "code", str, "exercise", default="")
    elif "code" in ex:
        p.add('"code" in [exercise] is only for  type = "predict"  (did you mean "starter_code"?)')
    if kind == "order" and solution is not None:
        count = len([line for line in solution.splitlines() if line.strip()])
        if count < 2:
            p.add('an "order" exercise needs a "solution" with at least 2 lines to put in order')
        elif count > MAX_ORDER_LINES:
            p.add(f'an "order" exercise can have at most {MAX_ORDER_LINES} lines (it has {count})')
        if "starter_code" in ex:
            p.add('"order" exercises don\'t use "starter_code": the lines come from "solution"')

    tests = _parse_tests(p, _section(p, data, "tests")) if "tests" in data else None
    if "tests" not in data:
        p.add("missing the [tests] section")
    if kind == "predict" and tests is not None:
        if tests.mode != "output" or len(tests.runs) != 1 or tests.runs[0].inputs:
            p.add('predict exercises need [tests] with just "expected_output" (no inputs, runs or function)')
    return {"explanation": explanation, "task": task, "starter_code": starter,
            "solution": solution, "hints": hints, "tests": tests, "questions": []}


def _parse_quiz(p: _Problems, data: dict, explanation: str) -> dict:
    if "tests" in data:
        p.add("quiz lessons don't use a [tests] section: the answers are in [[questions]]")
    ex = data.get("exercise", {})
    if not isinstance(ex, dict):
        p.add("[exercise] must be a section (a table)")
        ex = {}
    p.unknown(ex, {"task", "hints"}, "exercise")
    task = _field(p, ex, "task", str, "exercise", required=False, default="")
    hints = _field(p, ex, "hints", list, "exercise", required=False, default=[])
    if any(not isinstance(h, str) for h in hints):
        p.add('"hints" in [exercise] must be a list of text')
        hints = []

    raw = data.get("questions")
    questions = []
    if not isinstance(raw, list) or not raw or any(not isinstance(q, dict) for q in raw):
        p.add('a quiz needs [[questions]], each with question, choices and answer')
        raw = []
    for i, q in enumerate(raw, 1):
        where = f"question {i}"
        p.unknown(q, QUESTION_FIELDS, where)
        text = _field(p, q, "question", str, where, default="")
        choices = _field(p, q, "choices", list, where, default=[])
        if any(not isinstance(c, str) for c in choices) or len(choices) < 2:
            p.add(f'"choices" in [{where}] must be a list of at least 2 texts')
            choices = []
        answer = _field(p, q, "answer", int, where, default=1)
        if choices and not 1 <= answer <= len(choices):
            p.add(f'"answer" in [{where}] must be the number of the right choice, from 1 to {len(choices)}')
            answer = 1
        explain = _field(p, q, "explain", str, where, required=False, default="")
        questions.append(QuizQuestion(text, choices, answer - 1, explain))
    return {"explanation": explanation, "task": task, "starter_code": "", "solution": None,
            "hints": hints, "tests": None, "questions": questions}


# ----- variants -----------------------------------------------------------
#
#   [[variants]]
#   n = 5
#   numbers = "1\n2\n3\n4\n5"
#
# {{n}} anywhere in the explanation, exercise or tests is replaced by the
# variant's value. Inside [tests] cases, a value that is exactly "{{n}}" keeps
# its type (a number stays a number).

PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_]\w*)\s*\}\}")
FIXED_FIELDS = {"id", "title", "unit", "order", "type", "variants"}


def _parse_variants(p: _Problems, data: dict) -> list[dict]:
    if "variants" not in data:
        return []
    raw = data["variants"]
    if not isinstance(raw, list) or not raw or any(not isinstance(v, dict) for v in raw):
        p.add("variants must be written as [[variants]] tables, each with values like  n = 5")
        return []
    names = set(raw[0])
    for i, v in enumerate(raw, 1):
        for key, value in v.items():
            if not key.isidentifier():
                p.add(f'variant {i}: "{key}" is not a valid name (use letters, digits and _)')
            if isinstance(value, dict):
                p.add(f'variant {i}: "{key}" must be text, a number or a list')
        if set(v) != names:
            p.add(f"variant {i} must set the same names as variant 1: {', '.join(sorted(names))}")
    return raw


def _substitute(value, values: dict, missing: set, typed: bool = False):
    if isinstance(value, str):
        if typed:
            m = PLACEHOLDER_RE.fullmatch(value)
            if m and m.group(1) in values:
                return values[m.group(1)]

        def fill(m):
            if m.group(1) in values:
                return str(values[m.group(1)])
            missing.add(m.group(1))
            return m.group(0)
        return PLACEHOLDER_RE.sub(fill, value)
    if isinstance(value, list):
        return [_substitute(v, values, missing, typed) for v in value]
    if isinstance(value, dict):
        return {k: _substitute(v, values, missing, typed) for k, v in value.items()}
    return value


def _apply_variant(data: dict, values: dict, missing: set) -> dict:
    out = {}
    for key, value in data.items():
        if key in FIXED_FIELDS:
            out[key] = value
        elif key == "tests" and isinstance(value, dict):
            out[key] = {k: _substitute(v, values, missing, typed=(k == "cases"))
                        for k, v in value.items()}
        else:
            out[key] = _substitute(value, values, missing)
    return out


def _parse_run(p: _Problems, data: dict, where: str) -> OutputRun:
    expected = _field(p, data, "expected_output", str, where, default="")
    inputs = _field(p, data, "inputs", list, where, required=False, default=[])
    if any(not isinstance(x, str) for x in inputs):
        p.add(f'"inputs" in [{where}] must be a list of text, e.g. ["Ana", "12"]')
        inputs = []
    return OutputRun(tuple(inputs), expected)


def _parse_tests(p: _Problems, t: dict) -> Tests | None:
    p.unknown(t, TESTS_FIELDS, "tests")
    must_use = _field(p, t, "must_use", list, "tests", required=False, default=[])
    bad = [w for w in must_use if not is_valid_requirement(w)]
    if bad:
        p.add(f'"must_use" in [tests] has unknown entries: {bad}. Use names like '
              f'"for", "while", "if", "def", "fstring", "try", or a function name such as "len"')
    tests = _parse_checks(p, {k: v for k, v in t.items() if k != "must_use"})
    if tests is None:
        return None
    return replace(tests, must_use=tuple(w for w in must_use if w not in bad))


def _parse_checks(p: _Problems, t: dict) -> Tests | None:
    checks_output = "expected_output" in t or "runs" in t
    checks_function = "function" in t or "cases" in t

    if checks_output and checks_function:
        p.add("[tests] must check the output OR a function, not both")
        return None

    if checks_function:
        name = _field(p, t, "function", str, "tests")
        if name is not None and not name.isidentifier():
            p.add(f'"function" in [tests] must be a valid Python name, not "{name}"')
        raw = _field(p, t, "cases", list, "tests", default=None)
        if raw == []:
            p.add('"cases" in [tests] is empty')
        cases = []
        for i, c in enumerate(raw or [], 1):
            where = f"tests, case {i}"
            if not isinstance(c, dict):
                p.add(f"case {i} in [tests] must look like {{ args = [1, 2], expect = 3 }}")
                continue
            p.unknown(c, CASE_FIELDS, where)
            args = c.get("args", [])
            if not isinstance(args, list):
                p.add(f'"args" in [{where}] must be a list, e.g. args = [2, 3]')
                continue
            if "expect" not in c:
                p.add(f'missing "expect" in [{where}]')
                continue
            cases.append(FunctionCase(args, c["expect"]))
        return Tests("function", function=name, cases=cases)

    if "runs" in t:
        if "expected_output" in t or "inputs" in t:
            p.add('use either "runs" or "expected_output"/"inputs" in [tests], not both')
        raw = _field(p, t, "runs", list, "tests", default=[])
        if not raw:
            p.add('"runs" in [tests] is empty')
        runs = []
        for i, r in enumerate(raw, 1):
            where = f"tests, run {i}"
            if not isinstance(r, dict):
                p.add(f'run {i} in [tests] must look like {{ inputs = ["Ana"], expected_output = "..." }}')
                continue
            p.unknown(r, RUN_FIELDS, where)
            runs.append(_parse_run(p, r, where))
        return Tests("output", runs=runs)

    if "expected_output" in t:
        return Tests("output", runs=[_parse_run(p, t, "tests")])

    p.add('[tests] needs "expected_output" (or "runs"), or "function" with "cases"')
    return None


# ----- packs --------------------------------------------------------------

def parse_pack_meta(text: str, source: str = "pack.toml") -> dict:
    data = _parse_toml(text, source)
    p = _Problems(source)
    p.unknown(data, PACK_FIELDS, None)
    pack_id = _field(p, data, "id", str, None)
    if pack_id is not None and not ID_RE.match(pack_id):
        p.add(f'"id" {ID_RULE}')
    name = _field(p, data, "name", str, None)
    author = _field(p, data, "author", str, None, required=False, default="Unknown")
    description = _field(p, data, "description", str, None, required=False, default="")
    units = _field(p, data, "units", list, None, required=False, default=[])
    if any(not isinstance(u, str) for u in units):
        p.add('"units" must be a list of unit names, e.g. ["First steps", "Loops"]')
        units = []
    version = data.get("version", "1")
    if isinstance(version, bool) or not isinstance(version, (str, int, float)):
        p.add('"version" must be text, e.g. "1.0"')
        version = "1"
    if p.items:
        raise LessonFormatError(p.items)
    return {"id": pack_id, "name": name, "author": author, "version": str(version),
            "description": description, "units": units}


def build_pack(meta: dict, lessons: list[Lesson], builtin: bool = False,
               path: Path | None = None) -> Pack:
    problems = []
    seen: dict[str, str] = {}
    for lesson in lessons:
        if lesson.id in seen:
            problems.append(f'{lesson.source}: lesson id "{lesson.id}" is already used by {seen[lesson.id]}')
        seen.setdefault(lesson.id, lesson.source)
    if not lessons:
        problems.append("This pack has no lessons (put .toml files in the lessons/ folder).")
    if problems:
        raise LessonFormatError(problems)

    # Units follow the order listed in pack.toml; any others go after, A-Z.
    names = list(dict.fromkeys(meta["units"]))
    names += sorted({l.unit for l in lessons} - set(names))
    units = []
    for name in names:
        in_unit = sorted((l for l in lessons if l.unit == name), key=lambda l: (l.order, l.id))
        if in_unit:
            units.append(Unit(name, in_unit))
    return Pack(id=meta["id"], name=meta["name"], author=meta["author"],
                version=meta["version"], description=meta["description"],
                units=units, builtin=builtin, path=path)


def load_pack_files(files: dict[str, str], builtin: bool = False,
                    path: Path | None = None) -> Pack:
    """files maps 'pack.toml' and 'lessons/....toml' to their text."""
    if "pack.toml" not in files:
        raise LessonFormatError(["pack.toml is missing"])
    meta = parse_pack_meta(files["pack.toml"])
    problems, lessons = [], []
    for name in sorted(files):
        if name == "pack.toml":
            continue
        try:
            lessons.append(parse_lesson(files[name], name, meta["id"]))
        except LessonFormatError as e:
            problems += e.problems
    if problems:
        raise LessonFormatError(problems)
    return build_pack(meta, lessons, builtin=builtin, path=path)


def read_pack_dir(path: Path) -> dict[str, str]:
    """Read pack.toml and lessons/**/*.toml from a folder."""
    files, problems = {}, []
    candidates = [path / "pack.toml"] + sorted((path / "lessons").rglob("*.toml"))
    for file in candidates:
        if not file.exists():
            continue
        rel = file.relative_to(path).as_posix()
        try:
            files[rel] = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            problems.append(f"{rel}: the file must be saved as UTF-8 text")
    if problems:
        raise LessonFormatError(problems)
    return files


def load_pack_dir(path: Path, builtin: bool = False) -> Pack:
    return load_pack_files(read_pack_dir(path), builtin=builtin, path=path)
