"""Build the web version of Python Tutor into a folder ready for GitHub Pages.

    python tools/build_web.py            -> site/
    python tools/build_web.py --serve    -> build, then open http://localhost:8000

What goes into site/:
    web/*            the page, styles, JavaScript, service worker, icons
    python.zip       the desktop app's own Python modules + the lessons, run in the browser
    pyodide/         Python for the browser (downloaded once, checked, then cached in tools/.cache)

Only the Python standard library is needed to run this.
"""

import base64
import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
OUT = ROOT / "site"
CACHE = ROOT / "tools" / ".cache"

PYODIDE_VERSION = "314.0.8"       # Python 3.14, the same as the desktop app
PYODIDE_FILES = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]

# The desktop app's modules that also run in the browser (no Qt in any of them).
PYTHON_MODULES = ["course", "checker/harness.py", "checker/evaluate.py", "friendly_errors.py", "explain_code.py",
                  "completion.py", "tracer/script.py"]


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def pyodide_tarball() -> bytes:
    """The Pyodide npm package, checked against npm's published SHA-512."""
    path = CACHE / f"pyodide-{PYODIDE_VERSION}.tgz"
    meta = json.loads(fetch(f"https://registry.npmjs.org/pyodide/{PYODIDE_VERSION}")) if not path.exists() else None
    if meta is not None:
        print(f"Downloading Pyodide {PYODIDE_VERSION}...")
        data = fetch(meta["dist"]["tarball"])
        algo, _, expected = meta["dist"]["integrity"].partition("-")
        actual = base64.b64encode(hashlib.new(algo, data).digest()).decode()
        if algo != "sha512" or actual != expected:
            sys.exit("The Pyodide download doesn't match npm's checksum. Not using it.")
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return path.read_bytes()


def copy_pyodide(dest: Path) -> None:
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(pyodide_tarball()), mode="r:gz") as tar:
        for name in PYODIDE_FILES:
            member = tar.getmember(f"package/{name}")
            (dest / name).write_bytes(tar.extractfile(member).read())


def build_python_zip(dest: Path) -> None:
    """The bridge, the shared modules and every lesson file, in one zip."""
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(WEB / "py" / "web_bridge.py", "web_bridge.py")
        # checker/__init__.py imports the Qt-based checker: the browser gets an empty one.
        z.writestr("checker/__init__.py", '"""Web build: only harness and evaluate."""\n')
        # Same for tracer/__init__.py (it runs traces in a Qt process): the browser only needs script.py.
        z.writestr("tracer/__init__.py", '"""Web build: only the trace script."""\n')
        for item in PYTHON_MODULES:
            path = ROOT / item
            files = sorted(path.rglob("*.py")) if path.is_dir() else [path]
            for file in files:
                if "__pycache__" not in file.parts:
                    z.write(file, file.relative_to(ROOT).as_posix())
        for file in sorted((ROOT / "lessons").rglob("*")):
            if file.is_file():
                z.write(file, file.relative_to(ROOT).as_posix())


def build() -> Path:
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(WEB, OUT, ignore=shutil.ignore_patterns("py", "tests", "__pycache__", ".*"))
    build_python_zip(OUT / "python.zip")
    copy_pyodide(OUT / "pyodide")
    (OUT / ".nojekyll").write_text("")          # serve files as they are

    files = sorted(p.relative_to(OUT).as_posix() for p in OUT.rglob("*")
                   if p.is_file() and p.name not in ("sw.js", ".nojekyll"))
    large = [f for f in files if f.startswith("pyodide/") or f == "python.zip"]
    shell = ["./"] + [f for f in files if f not in large]
    digest = hashlib.sha256()
    for f in files:
        digest.update(f.encode() + (OUT / f).read_bytes())
    version = digest.hexdigest()[:12]
    sw = (OUT / "sw.js").read_text(encoding="utf-8")
    sw = (sw.replace('"__VERSION__"', json.dumps(version))
            .replace("__SHELL_FILES__", json.dumps(shell))
            .replace("__LARGE_FILES__", json.dumps(large)))
    (OUT / "sw.js").write_text(sw, encoding="utf-8")
    size = sum((OUT / f).stat().st_size for f in files) / 1e6
    print(f"Built {OUT} (version {version}, {len(files)} files, {size:.1f} MB)")
    return OUT


def serve(folder: Path, port: int = 8000) -> None:
    import functools
    import http.server
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(folder))
    handler.extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                              ".wasm": "application/wasm", ".mjs": "text/javascript",
                              ".webmanifest": "application/manifest+json"}
    print(f"Serving on http://localhost:{port}  (Ctrl+C to stop)")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()


if __name__ == "__main__":
    site = build()
    if "--serve" in sys.argv:
        serve(site)
