"""Installing packages for learner code in the desktop app.

Packages go into the app's own virtual environment (in the data folder), so
they never change the computer's Python. It is created on the first install,
and can still import what the app itself has (NumPy, matplotlib).
"""

import os
import subprocess
import sys
import sysconfig
import urllib.error
import urllib.request
import venv
from importlib import metadata
from pathlib import Path

import package_info
import paths

PIP_TIME_LIMIT_S = 600
_HIDE_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)     # Windows: no black console flash


def env_dir() -> Path:
    return paths.data_dir() / "python-env"


def _env_python_path() -> Path:
    return env_dir() / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _marker() -> Path:
    return env_dir() / "pytutor-ready.txt"


def _version() -> str:
    return f"{sys.version_info[0]}.{sys.version_info[1]}"


def env_python() -> str | None:
    """The environment's Python, or None if there isn't a usable one yet."""
    try:
        ready = _marker().read_text(encoding="utf-8") == _version()
    except OSError:
        return None
    return str(_env_python_path()) if ready and _env_python_path().exists() else None


def _site_packages() -> Path:
    if os.name == "nt":
        return env_dir() / "Lib" / "site-packages"
    return env_dir() / "lib" / f"python{_version()}" / "site-packages"


def ensure_env() -> str:
    python = env_python()
    if python:
        return python
    if getattr(sys, "frozen", False):
        raise RuntimeError("This build of Python Tutor has no Python that can install packages.")
    venv.EnvBuilder(with_pip=True, clear=True).create(env_dir())
    # Let it import the packages the app was installed with.
    own = dict.fromkeys(sysconfig.get_paths()[k] for k in ("purelib", "platlib"))
    (_site_packages() / "pytutor_app.pth").write_text("\n".join(own) + "\n", encoding="utf-8")
    _marker().write_text(_version(), encoding="utf-8")
    return str(_env_python_path())


def _pip(python: str, *args: str) -> None:
    try:
        proc = subprocess.run([python, "-I", "-m", "pip", *args, "--disable-pip-version-check", "--no-input"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=PIP_TIME_LIMIT_S, creationflags=_HIDE_WINDOW)
    except subprocess.TimeoutExpired:
        raise RuntimeError("It took too long. Check your internet connection and try again.") from None
    if proc.returncode != 0:
        lines = [l for l in proc.stderr.splitlines() if l.startswith("ERROR")]
        raise RuntimeError("\n".join(lines[-5:]) or proc.stderr[-800:].strip() or "pip failed.")


def _checked(name: str) -> str:
    cleaned = package_info.clean_name(name)
    if not cleaned:
        raise ValueError("Type just the package's name, for example: requests")
    return cleaned


def install(name: str) -> None:
    name = _checked(name)
    _pip(ensure_env(), "install", name)


def uninstall(name: str) -> None:
    name = _checked(name)
    python = env_python()
    if python:
        _pip(python, "uninstall", "--yes", name)


def installed() -> list[tuple[str, str]]:
    """(name, version) of everything in the environment, apart from pip."""
    if not env_python():
        return []
    found = {d.metadata["Name"]: d.version for d in metadata.distributions(path=[str(_site_packages())])}
    found.pop("pip", None)
    return sorted(found.items(), key=lambda item: item[0].lower())


def lookup(name: str) -> dict:
    """Ask PyPI about one package."""
    name = _checked(name)
    try:
        with urllib.request.urlopen(package_info.PYPI_URL.format(name=name), timeout=20) as response:
            return package_info.parse_info(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError(f"There is no package called “{name}”. Check the spelling.") from None
        raise RuntimeError(f"PyPI answered with error {e.code}.") from None
    except urllib.error.URLError:
        raise RuntimeError("Can't reach PyPI. Check your internet connection.") from None
