"""Python for the Android app: does the job of web/worker.js, but with real Python.

The page sends the same messages it sends the web worker; lessons, checking and
running are handled by web/py/web_bridge.py, unchanged.
"""

import base64
import ctypes
import json
import os
import queue
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

_listener = None
_bridge = None
_inputs = queue.Queue()
_job_thread = None              # thread id while learner code may be running
_lock = threading.Lock()
_real_sleep = time.sleep
_STOP = object()


def setup(listener, files_dir: str, zip_path: str) -> None:
    """Unpack the app's modules and lessons, and point web_bridge at phone folders."""
    global _listener, _bridge
    _listener = listener
    files = Path(files_dir)
    root = files / "tutor"
    shutil.rmtree(root, ignore_errors=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(root)
    sys.path.insert(0, str(root))
    os.environ["MPLBACKEND"] = "Agg"        # graphs are saved to files
    os.environ.setdefault("MPLCONFIGDIR", str(files / "matplotlib"))
    time.sleep = _sleep
    import web_bridge
    web_bridge.ROOT = root
    web_bridge.PACKS = files / "packs"
    web_bridge.PROJECT = files / "project"
    web_bridge.PACKS.mkdir(exist_ok=True)
    os.chdir(files)
    _bridge = web_bridge


def _sleep(seconds):
    """time.sleep() in small steps, so that Stop can interrupt it."""
    end = time.monotonic() + max(0, seconds)
    while True:
        left = end - time.monotonic()
        if left <= 0:
            return
        _real_sleep(min(0.05, left))


def _post(**message) -> None:
    _listener.post(json.dumps(message))


def _send(text, kind) -> None:
    _post(type="out", text=text, kind=kind)
    _real_sleep(0.01)                       # a print() in an endless loop mustn't flood the screen


def _read_line():
    _post(type="need-input")
    line = _inputs.get()
    if line is _STOP:
        raise KeyboardInterrupt
    return line


def send_input(text: str) -> None:
    _inputs.put(text)


def interrupt() -> None:
    """Stop: raise KeyboardInterrupt in the running program."""
    with _lock:
        if _job_thread is not None:
            ctypes.pythonapi.PyThreadState_SetAsyncExc(
                ctypes.c_ulong(_job_thread), ctypes.py_object(KeyboardInterrupt))
            _inputs.put(_STOP)


def handle(text: str) -> None:
    """One message from the page."""
    global _job_thread
    msg = json.loads(text)
    kind, number = msg["type"], msg.get("id")
    try:
        if kind == "init":
            _bridge._session = None
            _post(type="ready", data=json.loads(_bridge.load()))
            return
        while not _inputs.empty():
            _inputs.get()
        with _lock:
            _job_thread = threading.get_ident()
        try:
            reply = _job(kind, msg)
        finally:
            with _lock:
                _job_thread = None
        _post(type="result", id=number, value=reply)
    except KeyboardInterrupt:
        _post(type="result", id=number, value="stopped" if kind == "run" else None)
    except BaseException as error:          # nothing may end the app
        _post(type="failed", id=number, message=str(error))


def _job(kind: str, msg: dict):
    if kind == "call":
        return json.loads(getattr(_bridge, msg["fn"])(*msg["args"]))
    if kind == "import":
        folder = _bridge.PACKS.parent / "import"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        safe = "".join(c if c.isalnum() or c in "_.- " else "_" for c in msg["name"])[-100:]
        path = folder / (safe or "lessons")
        path.write_bytes(base64.b64decode(msg["bytes"]))
        return json.loads(_bridge.preview(str(path)))
    if kind == "packages":
        return _packages(msg["action"], msg.get("name", ""))
    if kind == "terminal":
        return json.loads(_bridge.terminal(msg["line"], _send, _read_line))
    if kind == "run":
        project = msg.get("project")
        if project:
            _bridge.open_project(json.dumps(project))
        try:
            return _bridge.run(msg["code"], _send, _read_line)
        finally:
            if project:
                _post(type="files", files=json.loads(_bridge.close_project()))
    raise ValueError(f"Unknown message: {kind}")


def _packages(action: str, text: str):
    if action == "command":
        return json.loads(_bridge.terminal_command(text))
    if action == "search":
        return json.loads(_bridge.package_search(text))
    if action == "list":
        return []
    name = json.loads(_bridge.package_clean(text))
    if not name:
        raise ValueError("Type just the package's name, for example: requests")
    if action == "lookup":
        try:
            with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=20) as response:
                return json.loads(_bridge.package_parse(response.read().decode()))
        except urllib.error.HTTPError as error:
            raise ValueError(f"PyPI has no package called “{name}” (error {error.code}).")
        except OSError:
            raise ValueError("Can't reach PyPI. Check your internet connection.")
    raise ValueError("Installing packages isn't available in the Android app yet. "
                     "NumPy and matplotlib are already included.")
