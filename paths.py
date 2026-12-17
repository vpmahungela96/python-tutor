"""Where the app finds its own files and where it keeps the user's data."""

import os
import sys
from pathlib import Path


def app_root() -> Path:
    """Folder holding the app's own files (lessons, docs).

    When packaged with PyInstaller (Stage 6) files live in sys._MEIPASS.
    """
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def builtin_lessons_dir() -> Path:
    return app_root() / "lessons"


def docs_dir() -> Path:
    return app_root() / "docs"


def data_dir() -> Path:
    """Per-user data folder: progress database and imported packs.

    PYTUTOR_DATA_DIR overrides it (used by tests).
    """
    override = os.environ.get("PYTUTOR_DATA_DIR")
    if override:
        path = Path(override)
    else:
        base = os.environ.get("APPDATA") or str(Path.home())
        path = Path(base) / "PythonTutor"
    path.mkdir(parents=True, exist_ok=True)
    return path


def packs_dir() -> Path:
    path = data_dir() / "packs"
    path.mkdir(parents=True, exist_ok=True)
    return path
