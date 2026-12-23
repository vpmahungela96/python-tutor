"""The program that records a step-by-step trace of the learner's code.

It runs in its own Python process (like Check), executes the code under
sys.settrace and records, before each line runs, the line number, the
variables of every active function and how much output exists so far.
The result is written as JSON after a secret marker.
"""

import inspect
import json

from friendly_errors import user_traceback

TRACE_BODY = r'''
import builtins, io, json, reprlib, sys, types

FILENAME = "<your code>"
MAIN = "main program"

shorten = reprlib.Repr()
shorten.maxstring = 60
shorten.maxother = 60
shorten.maxlist = shorten.maxtuple = shorten.maxset = shorten.maxdict = 12
shorten.maxlevel = 3

out = io.StringIO()
pending = list(INPUTS)
steps = []
result = {"steps": steps, "output": "", "error": None, "truncated": False, "needs_input": False}


class TooManySteps(Exception):
    pass


def fake_input(prompt=""):
    out.write(str(prompt))
    if not pending:
        result["needs_input"] = True
        raise EOFError("the program asked for more input than was given")
    value = pending.pop(0)
    out.write(value + "\n")
    return value


def describe(value):
    if isinstance(value, types.FunctionType):
        return f"function {value.__name__}()", "function"
    if isinstance(value, type):
        return f"class {value.__name__}", "class"
    try:
        text = shorten.repr(value)
    except Exception:
        text = "?"
    return text, type(value).__name__


def variables(frame, is_main):
    names = frame.f_globals if is_main else frame.f_locals
    found = {}
    for name, value in list(names.items()):
        if name.startswith("__") or isinstance(value, types.ModuleType):
            continue
        found[name] = describe(value)
    return found


def stack_of(frame):
    frames = []
    while frame is not None and frame.f_code.co_filename == FILENAME:
        is_main = frame.f_code.co_name == "<module>"
        frames.append({"name": MAIN if is_main else frame.f_code.co_name + "()",
                       "line": frame.f_lineno, "vars": variables(frame, is_main)})
        frame = frame.f_back
    frames.reverse()          # main program first, current function last
    return frames


def record(frame, event, extra=None):
    if len(steps) >= MAX_STEPS:
        result["truncated"] = True
        raise TooManySteps()
    step = {"line": frame.f_lineno, "event": event, "stack": stack_of(frame), "out": len(out.getvalue())}
    if extra:
        step.update(extra)
    steps.append(step)


def local_trace(frame, event, arg):
    if event == "line" and frame.f_lineno:     # line 0: Python starting up (code with only comments)
        record(frame, "line")
    elif event == "return" and frame.f_code.co_name != "<module>":
        record(frame, "return", {"value": describe(arg)[0]})
    return local_trace


def global_trace(frame, event, arg):
    if frame.f_code.co_filename != FILENAME:
        return None               # don't trace Python's own code
    if event == "call" and frame.f_code.co_name != "<module>":
        record(frame, "call")
    return local_trace


def main():
    if FOLDER:                # a saved file: let it import and open its neighbours
        import os
        sys.path.insert(0, FOLDER)
        sys.dont_write_bytecode = True
        os.chdir(FOLDER)
    builtins.input = fake_input
    real_stdout = sys.stdout
    sys.stdout = out
    namespace = {"__name__": "__main__"}
    try:
        code = compile(CODE, FILENAME, "exec")
    except SyntaxError as exc:
        result["error"] = {"type": type(exc).__name__, "message": exc.msg, "line": exc.lineno,
                           "traceback": user_traceback(exc, CODE)}
        code = None
    if code is not None:
        sys.settrace(global_trace)
        try:
            exec(code, namespace)
        except TooManySteps:
            pass
        except BaseException as exc:
            sys.settrace(None)
            tb, line = exc.__traceback__, None
            while tb is not None:
                if tb.tb_frame.f_code.co_filename == FILENAME:
                    line = tb.tb_lineno
                tb = tb.tb_next
            result["error"] = {"type": type(exc).__name__, "message": str(exc), "line": line,
                               "traceback": user_traceback(exc, CODE)}
        finally:
            sys.settrace(None)
        if result["error"] is None and not result["truncated"]:
            # One last step showing the final state.
            final = {name: describe(v) for name, v in namespace.items()
                     if not name.startswith("__") and not isinstance(v, types.ModuleType)}
            steps.append({"line": None, "event": "end", "out": len(out.getvalue()),
                          "stack": [{"name": MAIN, "line": None, "vars": final}]})
    sys.stdout = real_stdout
    result["output"] = out.getvalue()
    sys.__stdout__.write("\n" + TOKEN + json.dumps(result) + "\n")
    sys.__stdout__.flush()


main()
'''


def build_trace_script(code: str, inputs: list[str], token: str, max_steps: int,
                       folder: str | None = None) -> str:
    header = (f"CODE = {json.dumps(code)}\n"
              f"INPUTS = {json.dumps(list(inputs))}\n"
              f"TOKEN = {json.dumps(token)}\n"
              f"MAX_STEPS = {int(max_steps)}\n"
              f"FOLDER = {folder!r}\n")
    return header + inspect.getsource(user_traceback) + TRACE_BODY
