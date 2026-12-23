"""Running the trace script and reading its result."""

import json
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from checker.harness import new_token
from runner import CodeRunner, default_python

from .script import build_trace_script

MAX_STEPS = 1000
TRACE_TIME_LIMIT_S = 20


@dataclass
class Frame:
    name: str                       # "main program" or "greet()"
    line: int | None
    vars: dict[str, tuple[str, str]]  # name -> (value text, type name)


@dataclass
class Step:
    line: int | None                # line about to run (None: program finished)
    event: str                      # "line", "call", "return" or "end"
    stack: list[Frame]
    out: int                        # length of the output so far
    value: str | None = None        # return value (event "return")


@dataclass
class Trace:
    steps: list[Step] = field(default_factory=list)
    output: str = ""
    error: dict | None = None       # {"type", "message", "line"}
    truncated: bool = False         # stopped after MAX_STEPS
    needs_input: bool = False       # asked for more input than was given
    failed: str | None = None       # couldn't trace at all (timeout, crash)


def parse_trace(stdout: str, token: str, reason: str = "done") -> Trace:
    if reason == "timeout":
        return Trace(failed=f"The program took longer than {TRACE_TIME_LIMIT_S} seconds "
                            "(maybe an endless loop?).")
    if reason == "stopped":
        return Trace(failed="Stopped.")
    pos = stdout.rfind(token)
    if pos < 0:
        return Trace(failed="The program couldn't be traced.")
    try:
        data = json.loads(stdout[pos + len(token):].strip().splitlines()[0])
    except (ValueError, IndexError):
        return Trace(failed="The program couldn't be traced.")
    steps = [Step(line=s["line"], event=s["event"], out=s["out"], value=s.get("value"),
                  stack=[Frame(f["name"], f["line"], {k: tuple(v) for k, v in f["vars"].items()})
                         for f in s["stack"]])
             for s in data["steps"]]
    return Trace(steps=steps, output=data["output"], error=data["error"],
                 truncated=data["truncated"], needs_input=data["needs_input"])


def trace_sync(code: str, inputs: list[str] = (), max_steps: int = MAX_STEPS,
               time_limit_s: float = TRACE_TIME_LIMIT_S) -> Trace:
    """Blocking version (for tests and tools)."""
    token = new_token()
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "trace.py"
        script.write_text(build_trace_script(code, list(inputs), token, max_steps), encoding="utf-8")
        try:
            proc = subprocess.run([default_python(), "-I", "-u", "-X", "utf8", str(script)], cwd=tmp,
                                  input="", capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=time_limit_s)
        except subprocess.TimeoutExpired:
            return parse_trace("", token, "timeout")
    return parse_trace(proc.stdout, token)


class Tracer(QObject):
    """Non-blocking tracing for the window."""
    traced = Signal(object)   # Trace

    def __init__(self, parent=None):
        super().__init__(parent)
        self._out: list[str] = []
        self._token = ""
        self._runner = CodeRunner(time_limit_s=TRACE_TIME_LIMIT_S, parent=self)
        self._runner.output.connect(self._out.append)
        self._runner.finished.connect(self._done)

    def is_busy(self) -> bool:
        return self._runner.is_running()

    def trace(self, code: str, inputs: list[str], folder: str | None = None) -> None:
        if self.is_busy():
            return
        self._out.clear()
        self._token = new_token()
        self._runner.run(build_trace_script(code, inputs, self._token, MAX_STEPS, folder))

    def stop(self) -> None:
        self._runner.stop()

    def _done(self, _code: int, reason: str) -> None:
        self.traced.emit(parse_trace("".join(self._out), self._token, reason))
