"""The Python side of the web version, running in the browser (Pyodide, in a Web Worker).

It reuses the desktop app's own modules, unchanged:
    course/            lesson files, packs, reference, answer checks
    checker/harness    the program that tests learner code
    checker/evaluate   turning test results into friendly feedback
    friendly_errors    plain-language error explanations
    explain_code       "what each line does" for the solution view
    course/packs       importing .pypack / .toml lessons, like the desktop app's Import
    tracer/script      👣 Step: the program that records each line and the variables
    completion         the live check that underlines syntax mistakes while typing

Imported packs live in /packs, which worker.js keeps in the browser's IndexedDB.

worker.js calls the functions at the bottom. Results go back to JavaScript as JSON text.
"""

import builtins
import contextlib
import importlib
import io
import json
import os
import shutil
import sys
import time
from dataclasses import asdict
from pathlib import Path

from checker.evaluate import evaluate
from checker.harness import build_harness, new_token
from course.answers import check_prediction
from course.compare import render as render_comparison
from course.library import Library
from course.packs import PackImportError, install, preview_import, remove_pack
from completion import describe_word, find_syntax_error
from course.reference import load_reference
from explain_code import explain_lines
from friendly_errors import ErrorInfo, explain, guide_text, parse_traceback, reading_guide, user_traceback
import package_info
import terminal_repl
from tracer.script import build_trace_script

ROOT = Path("/tutor")
PACKS = Path("/packs")
FILENAME = "<your code>"
PROJECT = Path("/tmp/project")     # the Playground's files, while a program uses them
MAX_FILE_BYTES = 500_000           # the same as web/js/project.js
_project = None                    # {"files", "folder", "cwd", ...} while one is open
_lessons = {}           # key -> Lesson (variant 0)
_pending = None         # the import the learner is being asked about


# ----- loading ----------------------------------------------------------------

def _lesson_json(lesson) -> dict:
    variants = []
    for i in range(lesson.variant_count):
        v = lesson.variant(i)
        tests = v.tests
        variants.append({
            "explanation": v.explanation, "task": v.task, "starter_code": v.starter_code,
            "hints": v.hints, "solution": v.solution, "order_lines": v.order_lines(),
            "expected": tests.runs[0].expected if tests and tests.mode == "output" and tests.runs else None,
            "inputs": list(tests.runs[0].inputs) if tests and tests.mode == "output" and tests.runs else [],
            "questions": [{"question": q.question, "choices": q.choices, "answer": q.answer,
                           "explain": q.explain} for q in v.questions],
        })
    return {"key": lesson.key, "id": lesson.id, "title": lesson.title, "kind": lesson.kind,
            "kind_label": lesson.kind_label, "variants": variants}


def load() -> str:
    """Every pack (built-in course first, then imports), the reference, and load problems."""
    library = Library(ROOT / "lessons", PACKS)
    library.reload()
    _lessons.clear()
    packs = []
    for pack in library.packs:
        for lesson in pack.lessons:
            _lessons[lesson.key] = lesson
        packs.append({"id": pack.id, "name": pack.name, "description": pack.description,
                      "author": pack.author, "version": pack.version, "builtin": pack.builtin,
                      "units": [{"name": u.name, "lessons": [_lesson_json(l) for l in u.lessons]}
                                for u in pack.units]})
    reference = [asdict(e) for e in load_reference(ROOT / "lessons" / "reference.toml")]
    return json.dumps({"packs": packs, "reference": reference, "errors": library.errors})


# ----- importing and removing packs (same rules as the desktop app) -------------

def preview(path: str) -> str:
    """Check a .pypack or .toml file; describe it so the learner can say yes or no."""
    global _pending
    _pending = None
    try:
        result = preview_import(Path(path), PACKS)
    except PackImportError as e:
        return json.dumps({"ok": False, "problems": e.problems})
    _pending = result
    pack = result.pack
    return json.dumps({"ok": True, "kind": result.kind, "name": pack.name, "author": pack.author,
                       "version": pack.version, "description": pack.description,
                       "lessons": len(pack.lessons), "units": len(pack.units),
                       "lesson_title": pack.lessons[0].title,
                       "installed_version": result.installed_version})


def install_pending() -> str:
    global _pending
    if _pending is None:
        return json.dumps({"ok": False, "problems": ["Nothing to import."]})
    install(_pending, PACKS)
    _pending = None
    return load()


def remove(pack_id: str) -> str:
    remove_pack(pack_id, PACKS)
    return load()


def _lesson(key: str, variant: int):
    return _lessons[key].variant(variant)


# ----- checking -----------------------------------------------------------------

def check(key: str, variant: int, code: str) -> str:
    """Run the lesson's tests on the code, like the desktop app's Check button."""
    lesson = _lesson(key, variant)
    token = new_token()
    harness = build_harness(code, lesson.tests, token)
    out = io.StringIO()
    real_stdout, real_stdin = sys.__stdout__, sys.stdin
    sys.__stdout__ = out                      # the harness writes its result line here
    sys.stdin = io.StringIO("")
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            exec(compile(harness, "<check>", "exec"), {"__name__": "__main__"})
        reason = "done"
    except KeyboardInterrupt:
        reason = "stopped"
    finally:
        sys.__stdout__, sys.stdin = real_stdout, real_stdin
    result = evaluate(lesson.tests, out.getvalue(), "", reason, token, code)
    data = asdict(result)
    # With a comparison, the last detail is a plain-text version: the page shows the table instead.
    if result.comparison:
        data["details"] = result.details[:-1]
        data["comparison_parts"] = [[text, kind] for text, kind in render_comparison(result.comparison)]
    return json.dumps(data, default=str)


def check_guess(key: str, variant: int, guess: str) -> str:
    lesson = _lesson(key, variant)
    ok, line = check_prediction(guess, lesson.tests.runs[0].expected)
    return json.dumps({"ok": ok, "line": line})


def solution_lines(key: str, variant: int) -> str:
    lesson = _lesson(key, variant)
    code = lesson.starter_code if lesson.kind == "predict" else (lesson.solution or "")
    return json.dumps([[line, note] for _, line, note in explain_lines(code.strip("\n"))])


# ----- 👣 step through, and the live underline ------------------------------------

MAX_STEPS = 1000        # the same as the desktop app (tracer/tracer.py)


def trace(code: str, inputs: list, project: str = "") -> str:
    """Run the code under the desktop app's trace script: every line, with the variables."""
    token = new_token()
    cwd = os.getcwd()
    if project:
        open_project(project)
    script = build_trace_script(code, [str(i) for i in inputs], token, MAX_STEPS,
                                _project["folder"] if _project else None)
    out = io.StringIO()
    real_stdout, real_stdin, real_input = sys.__stdout__, sys.stdin, builtins.input
    sys.__stdout__ = out                      # the script writes its result line here
    sys.stdin = io.StringIO("")
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            exec(compile(script, "<trace>", "exec"), {"__name__": "__main__"})
    except KeyboardInterrupt:
        return json.dumps({"failed": "Stopped."})
    finally:
        sys.settrace(None)
        sys.__stdout__, sys.stdin, builtins.input = real_stdout, real_stdin, real_input
        if project:
            close_project()                   # stepping never changes the learner's files
            os.chdir(cwd)
    text = out.getvalue()
    pos = text.rfind(token)
    if pos < 0:
        return json.dumps({"failed": "The program couldn't be traced."})
    data = json.loads(text[pos + len(token):].strip().splitlines()[0])
    error = data["error"]
    if error:
        error["tip"] = explain(error["type"], error["message"], code)
        if error.get("traceback"):
            info = ErrorInfo(error["type"], error["message"], error.get("line"))
            error["guide"] = guide_text(info, code, error["traceback"])
    data["max_steps"] = MAX_STEPS
    return json.dumps(data)


def live_check(code: str) -> str:
    """Compile (never run) the code; the first syntax mistake, explained, or null."""
    e = find_syntax_error(code)
    if e is None:
        return "null"
    try:
        compile(code, FILENAME, "exec", dont_inherit=True)
        python_says = f"{e.type}: {e.message}"
    except SyntaxError as exc:
        python_says = user_traceback(exc, code).rstrip()
    except (ValueError, OverflowError, RecursionError, MemoryError):
        python_says = f"{e.type}: {e.message}"
    guide = guide_text(ErrorInfo(e.type, e.message, e.line), code, python_says)
    guide = guide.replace(" (highlighted in your code)", " (underlined in your code)")
    return json.dumps({"line": e.line, "start": e.start, "end": e.end, "type": e.type,
                       "message": e.message, "python_says": python_says, "guide": guide})


def describe(code: str, pos: int) -> str:
    """Help for the word under the mouse (pos counts characters), or null."""
    return json.dumps(describe_word(code, pos))


# ----- running ------------------------------------------------------------------

class _Stream(io.TextIOBase):
    """print() output, sent to the page in small batches so it appears live."""

    def __init__(self, send, kind: str):
        self.send, self.kind, self.buffer, self.last = send, kind, [], time.monotonic()

    def writable(self):
        return True

    def write(self, text):
        self.buffer.append(text)
        if time.monotonic() - self.last > 0.05 or sum(map(len, self.buffer)) > 4000:
            self.flush()
        return len(text)

    def flush(self):
        if self.buffer:
            self.send("".join(self.buffer), self.kind)
            self.buffer = []
        self.last = time.monotonic()


def open_project(data: str) -> None:
    """Write the Playground's files out, so the program can import and open them."""
    global _project
    data = json.loads(data)
    shutil.rmtree(PROJECT, ignore_errors=True)
    PROJECT.mkdir(parents=True)
    for name in data.get("folders", []):
        (PROJECT / name).mkdir(parents=True, exist_ok=True)
    for name, text in data["files"].items():
        path = PROJECT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8", errors="replace"))
    folder = str((PROJECT / data["path"]).parent.resolve())
    _project = {"files": data["files"], "folder": folder, "cwd": os.getcwd(),
                "bytecode": sys.dont_write_bytecode}
    os.chdir(folder)
    sys.path.insert(0, folder)
    sys.dont_write_bytecode = True
    importlib.invalidate_caches()


def close_project() -> str:
    """Tidy up, and return the text files the program created or changed."""
    global _project
    changed = {}
    if _project is None:
        return json.dumps(changed)
    root = PROJECT.resolve()
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES or "__pycache__" in path.parts:
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue                        # pictures and other non-text files
        name = path.relative_to(root).as_posix()
        if _project["files"].get(name) != text and len(changed) < 50:
            changed[name] = text
    # Forget the project's modules, so the next run reads the files again.
    for name, module in list(sys.modules.items()):
        places = [getattr(module, "__file__", None) or "", *list(getattr(module, "__path__", []))]
        if any(str(p).startswith(str(root)) for p in places):
            del sys.modules[name]
    os.chdir(_project["cwd"])
    if _project["folder"] in sys.path:
        sys.path.remove(_project["folder"])
    sys.dont_write_bytecode = _project["bytecode"]
    shutil.rmtree(root, ignore_errors=True)
    _project = None
    return json.dumps(changed)


def _where_in_project(exc: BaseException) -> str:
    """"The problem is in helper.py, line 2." when the error happened in another file."""
    if _project is None:
        return ""
    root = str(PROJECT.resolve()) + "/"
    found = ""
    tb = exc.__traceback__
    while tb is not None:
        filename = tb.tb_frame.f_code.co_filename
        if filename.startswith(root):
            found = f"The problem is in {filename[len(root):]}, line {tb.tb_lineno}.\n"
        tb = tb.tb_next
    if isinstance(exc, SyntaxError) and str(exc.filename).startswith(root):
        found = f"The problem is in {exc.filename[len(root):]}, line {exc.lineno}.\n"
    return found


def run(code: str, send, read_line) -> str:
    """Run learner code. send(text, kind) shows output; read_line(prompt) waits for typed input.

    Returns "done", "error" or "stopped".
    """
    out, err = _Stream(send, "output"), _Stream(send, "error")

    def fake_input(prompt=""):
        out.write(str(prompt))
        out.flush()
        line = read_line()
        if line is None:
            raise EOFError("no input")
        send(line + "\n", "input")
        return line

    namespace = {"__name__": "__main__", "input": fake_input}
    status = "done"
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            exec(compile(code, FILENAME, "exec"), namespace)
        except SystemExit:
            pass
        except KeyboardInterrupt:
            status = "stopped"
        except EOFError:
            out.flush()
            send("\nThe program asked for input, but none was typed.\n", "error")
            status = "error"
        except BaseException as exc:
            out.flush()
            text = user_traceback(exc, code)        # Python's own words first
            send(text, "error")
            where = _where_in_project(exc)
            if where:
                send(where, "error")
            info = parse_traceback(text)
            if info:
                for part, kind in reading_guide(info, code, text):   # how to read it, what it means
                    send(part, kind)
                send("", f"line:{info.line or 0}")
            status = "error"
        finally:
            out.flush()
            err.flush()
    return status


# ----- terminal ---------------------------------------------------------------

_session = None


def terminal(line: str, send, read_line) -> str:
    """Run one line in the terminal. Variables are kept until Python restarts."""
    global _session
    out, err = _Stream(send, "output"), _Stream(send, "error")

    def fake_input(prompt=""):
        out.write(str(prompt))
        out.flush()
        typed = read_line()
        if typed is None:
            raise EOFError("no input")
        send(typed + "\n", "input")
        return typed

    if _session is None:
        _session = terminal_repl.Session()
    _session.locals["input"] = fake_input
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            # The console shows each result through sys.displayhook, which prints to sys.stdout.
            more = _session.feed(line)
        except KeyboardInterrupt:
            _session.resetbuffer()
            more = False
        finally:
            out.flush()
            err.flush()
    return json.dumps({"more": more})


def terminal_command(line) -> str:
    command, name = terminal_repl.parse_command(line)
    help_text = terminal_repl.HELP.replace("a Windows command prompt", "a system command prompt")
    return json.dumps({"command": command, "name": name, "help": help_text})


# ----- packages ---------------------------------------------------------------

def package_search(query) -> str:
    return json.dumps(package_info.search(query))


def package_clean(name) -> str:
    return json.dumps(package_info.clean_name(name))


def package_parse(text) -> str:
    return json.dumps(package_info.parse_info(text))
