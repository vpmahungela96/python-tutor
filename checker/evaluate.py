"""Turning the raw result of a check into friendly feedback.

No Qt here, so the web version (running in the browser with Pyodide) can use it too.
"""

import json
from dataclasses import dataclass, field

from course.compare import Comparison, compare_outputs, plain_text
from course.models import Tests
from course.requirements import missing_requirements
from friendly_errors import explain, parse_described, reading_guide


@dataclass
class CheckResult:
    passed: bool
    summary: str
    details: list[str] = field(default_factory=list)
    error: str | None = None        # the learner's error, e.g. "NameError: ... (line 2)"
    error_line: int | None = None   # line to highlight in the editor
    tip: str | None = None          # plain-language explanation of the error
    comparison: Comparison | None = None   # expected vs actual output, when they differ
    traceback: str | None = None    # Python's own error message, exactly as Python prints it
    # What to show about the error: Python's message, how to read it, then the
    # plain-English explanation. (text, kind) pieces for the output panel.
    error_parts: list = field(default_factory=list)


# ----- turning raw results into feedback ---------------------------------

def evaluate(tests: Tests, stdout: str, stderr: str, reason: str, token: str,
             code: str = "") -> CheckResult:
    result = _evaluate_run(tests, stdout, stderr, reason, token)
    if result.error:
        info = parse_described(result.error)
        python_says = (result.traceback or result.error).rstrip("\n") + "\n"
        result.error_parts = [("\n" + python_says, "error")]
        if info:
            result.error_line = info.line
            result.tip = explain(info.type, info.message, code)
            result.error_parts += reading_guide(info, code, result.traceback or "")
    if result.passed:
        missing = missing_requirements(code, tests.must_use)
        if missing:
            needed = " and ".join(missing)
            return CheckResult(False, f"Almost! The result is right, but this exercise asks you to use {needed}.",
                               ["Try again using what this lesson teaches."])
    return result


def _evaluate_run(tests: Tests, stdout: str, stderr: str, reason: str, token: str) -> CheckResult:
    if reason == "timeout":
        return CheckResult(False, "Your code took too long to finish.",
                           ["Is there a loop that never ends?"])
    if reason == "stopped":
        return CheckResult(False, "Checking was stopped.")

    idx = stdout.rfind(token)
    if idx == -1:
        extra = [stderr.strip()[-800:]] if stderr.strip() else []
        return CheckResult(False, "Checking could not finish.", extra)
    try:
        data = json.loads(stdout[idx + len(token):].strip().splitlines()[0])
    except (json.JSONDecodeError, IndexError):
        return CheckResult(False, "Checking could not finish.")

    if tests.mode == "output":
        return _evaluate_output(tests, data)
    return _evaluate_function(tests, data)


def _evaluate_output(tests: Tests, data: dict) -> CheckResult:
    total = len(tests.runs)
    for i, (run, got) in enumerate(zip(tests.runs, data["runs"]), 1):
        which = f" (test {i} of {total})" if total > 1 else ""
        details = []
        if run.inputs:
            details.append("Test input: " + ", ".join(run.inputs))
        if got["error"]:
            return CheckResult(False, f"Your program stopped with an error{which}.", details,
                               error=got["error"], traceback=got.get("traceback"))
        comparison = compare_outputs(run.expected, got["stdout"])
        if comparison.first is not None:
            details.append(plain_text(comparison))
            return CheckResult(False, f"Not quite: the output is different{which}.", details,
                               comparison=comparison)
    return CheckResult(True, "Correct! Well done.",
                       [f"All {total} tests passed."] if total > 1 else [])


def _evaluate_function(tests: Tests, data: dict) -> CheckResult:
    name = tests.function
    if data["error"]:
        return CheckResult(False, "Your program stopped with an error.",
                           error=data["error"], traceback=data.get("traceback"))
    if data["missing_function"]:
        return CheckResult(False, f'Couldn\'t find a function called "{name}".',
                           [f"Make sure your code has a line like:  def {name}(...):"])
    failed = [c for c in data["cases"] if not c["ok"]]
    total = len(data["cases"])
    if not failed:
        return CheckResult(True, "Correct! Well done.", [f"All {total} checks passed."])
    details = []
    for c in failed[:5]:
        if "error" in c:
            details.append(f"{c['call']} caused an error: {c['error']}")
        else:
            details.append(f"{c['call']} should return {c['expected']}, but it returned {c['got']}.")
    details.append(f"Passed {total - len(failed)} of {total} checks.")
    first = next((c for c in failed if "error" in c), None)
    return CheckResult(False, "Not quite: some checks failed.", details,
                       error=first and first["error"], traceback=first and first.get("traceback"))
