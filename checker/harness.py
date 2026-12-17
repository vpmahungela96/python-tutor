"""Builds the small Python program that tests a learner's code.

The harness runs in a separate process (like normal Run). It executes the
learner's code with prepared input, captures what it prints, calls their
function if needed, and writes one JSON result line after a secret marker.
"""

import inspect
import json
import secrets

from course.models import Tests
from friendly_errors import user_traceback

# Plain string (not an f-string): it is appended after the generated header.
_BODY = r'''
import contextlib, copy, io, json, math, sys, traceback

FILENAME = "<your code>"

def describe_error(exc):
    if isinstance(exc, SyntaxError) and exc.filename == FILENAME:
        return f"{type(exc).__name__}: {exc.msg} (line {exc.lineno})"
    line = None
    for frame in traceback.extract_tb(exc.__traceback__):
        if frame.filename == FILENAME:
            line = frame.lineno
    text = f"{type(exc).__name__}: {exc}"
    return f"{text} (line {line})" if line else text

def run_code(inputs):
    pending = list(inputs)
    out = io.StringIO()

    def fake_input(prompt=""):
        # Behaves like a terminal: shows the prompt, then the typed answer.
        print(prompt, end="")
        if not pending:
            raise EOFError("no more input")
        line = pending.pop(0)
        print(line)
        return line

    namespace = {"__name__": "__main__", "input": fake_input}
    error = tb = None
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(CODE, FILENAME, "exec"), namespace)
    except SystemExit:
        pass
    except EOFError:
        error = "Your program asked for more input than this test gives."
    except BaseException as exc:
        error = describe_error(exc)
        tb = user_traceback(exc, CODE)          # Python's own words
    return out.getvalue(), error, tb, namespace

def same(got, expected):
    if isinstance(got, bool) or isinstance(expected, bool):
        return isinstance(got, bool) and isinstance(expected, bool) and got == expected
    if isinstance(got, (int, float)) and isinstance(expected, (int, float)):
        return math.isclose(got, expected, rel_tol=1e-9, abs_tol=1e-9)
    if isinstance(got, (list, tuple)) and isinstance(expected, (list, tuple)):
        return len(got) == len(expected) and all(same(a, b) for a, b in zip(got, expected))
    if isinstance(got, dict) and isinstance(expected, dict):
        return got.keys() == expected.keys() and all(same(got[k], expected[k]) for k in got)
    return got == expected

def main():
    result = {"runs": [], "cases": [], "error": None, "missing_function": False}
    if SPEC["mode"] == "output":
        for inputs in SPEC["runs"]:
            out, error, tb, _ = run_code(inputs)
            result["runs"].append({"stdout": out, "error": error, "traceback": tb})
    else:
        name = SPEC["function"]
        _, error, tb, namespace = run_code([])
        fn = namespace.get(name)
        if error:
            result["error"] = error
            result["traceback"] = tb
        elif not callable(fn):
            result["missing_function"] = True
        else:
            for case in SPEC["cases"]:
                args = case["args"]
                call = f"{name}({', '.join(repr(a) for a in args)})"
                entry = {"call": call, "expected": repr(case["expect"])}
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        value = fn(*copy.deepcopy(args))
                    entry["ok"] = same(value, case["expect"])
                    entry["got"] = repr(value)
                except BaseException as exc:
                    entry["ok"] = False
                    entry["error"] = describe_error(exc)
                    entry["traceback"] = user_traceback(exc, CODE)
                result["cases"].append(entry)
    sys.__stdout__.write("\n" + TOKEN + json.dumps(result) + "\n")
    sys.__stdout__.flush()

main()
'''


def new_token() -> str:
    return "@@PYTUTOR-RESULT-" + secrets.token_hex(8) + "@@"


def build_harness(code: str, tests: Tests, token: str) -> str:
    if tests.mode == "output":
        spec = {"mode": "output", "runs": [list(r.inputs) for r in tests.runs]}
    else:
        spec = {"mode": "function", "function": tests.function,
                "cases": [{"args": c.args, "expect": c.expect} for c in tests.cases]}
    header = (f"CODE = {code!r}\n"
              f"SPEC = __import__('json').loads({json.dumps(spec, default=str)!r})\n"
              f"TOKEN = {token!r}\n")
    # The harness runs on its own, so it gets its own copy of user_traceback().
    return header + inspect.getsource(user_traceback) + _BODY
