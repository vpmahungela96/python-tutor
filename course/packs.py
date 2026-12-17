"""Importing and removing lesson packs.

A .pypack file is a zip containing:
    pack.toml
    lessons/*.toml

A single lesson .toml can also be imported; it goes into the "My lessons" pack.

Nothing is installed unless the whole file is valid. Installed files are
rebuilt from the validated lessons (pack.toml + lessons/<id>.toml), so
oddly named or extra files inside a zip are never written to disk.
"""

import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .loader import (LessonFormatError, build_pack, load_pack_files, parse_lesson,
                     parse_pack_meta, read_pack_dir)
from .models import Pack

MY_LESSONS_ID = "my-lessons"
RESERVED_IDS = {"core", MY_LESSONS_ID}
MAX_FILES = 500
MAX_FILE_BYTES = 1_000_000

MY_LESSONS_META = f'''id = "{MY_LESSONS_ID}"
name = "My lessons"
author = "You"
version = "1"
description = "Lessons you imported one at a time."
'''


class PackImportError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = list(problems)


@dataclass
class ImportPreview:
    """A validated file, ready to install once the learner agrees."""
    kind: str                     # "pack" or "lesson"
    pack: Pack                    # what it contains (for "lesson": a one-lesson pack)
    files: dict[str, str]         # files to write, relative to the pack folder
    installed_version: str | None  # version already installed, if any


def preview_import(path: Path, packs_dir: Path) -> ImportPreview:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pypack":
        return _preview_pack(path, packs_dir)
    if suffix == ".toml":
        return _preview_lesson(path, packs_dir)
    raise PackImportError([f"{path.name}: choose a .pypack lesson pack or a .toml lesson file"])


def _read_zip(path: Path) -> dict[str, str]:
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise PackImportError([f"{path.name} is not a valid lesson pack ({e})"]) from None
    with zf:
        members = [m for m in zf.infolist() if not m.is_dir()]
        if len(members) > MAX_FILES:
            raise PackImportError([f"{path.name} has too many files (more than {MAX_FILES})"])
        names = {m.filename.replace("\\", "/"): m for m in members}

        # Allow zips made by zipping the pack folder itself: "mypack/pack.toml"
        prefix = ""
        if "pack.toml" not in names:
            tops = [n for n in names if n.count("/") == 1 and n.endswith("/pack.toml")]
            if len(tops) == 1:
                prefix = tops[0][: -len("pack.toml")]

        files, problems = {}, []
        for name, info in names.items():
            if not name.startswith(prefix):
                continue
            rel = name[len(prefix):]
            if rel != "pack.toml" and not (rel.startswith("lessons/") and rel.endswith(".toml")):
                continue  # ignore anything else in the zip
            if info.file_size > MAX_FILE_BYTES:
                problems.append(f"{rel}: file is too large")
                continue
            try:
                files[rel] = zf.read(info).decode("utf-8")
            except UnicodeDecodeError:
                problems.append(f"{rel}: the file must be saved as UTF-8 text")
        if problems:
            raise PackImportError(problems)
        return files


def _installed_version(pack_id: str, packs_dir: Path) -> str | None:
    meta_file = packs_dir / pack_id / "pack.toml"
    if not meta_file.exists():
        return None
    try:
        return parse_pack_meta(meta_file.read_text(encoding="utf-8"))["version"]
    except (LessonFormatError, OSError, UnicodeDecodeError):
        return "unknown"


def _preview_pack(path: Path, packs_dir: Path) -> ImportPreview:
    files = _read_zip(path)
    try:
        pack = load_pack_files(files)
    except LessonFormatError as e:
        raise PackImportError(e.problems) from None
    if pack.id in RESERVED_IDS:
        raise PackImportError([f'pack.toml: the id "{pack.id}" is reserved; please choose another'])
    to_write = {"pack.toml": files["pack.toml"]}
    for lesson in pack.lessons:
        to_write[f"lessons/{lesson.id}.toml"] = files[lesson.source]
    return ImportPreview("pack", pack, to_write, _installed_version(pack.id, packs_dir))


def _preview_lesson(path: Path, packs_dir: Path) -> ImportPreview:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise PackImportError([f"{path.name}: file is too large"])
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise PackImportError([f"{path.name}: the file must be saved as UTF-8 text"]) from None
    except OSError as e:
        raise PackImportError([f"{path.name}: {e}"]) from None
    try:
        lesson = parse_lesson(text, path.name, MY_LESSONS_ID)
        pack = build_pack(parse_pack_meta(MY_LESSONS_META), [lesson])
    except LessonFormatError as e:
        raise PackImportError(e.problems) from None
    existing = packs_dir / MY_LESSONS_ID / "lessons" / f"{lesson.id}.toml"
    return ImportPreview("lesson", pack, {f"lessons/{lesson.id}.toml": text},
                         "existing" if existing.exists() else None)


def install(preview: ImportPreview, packs_dir: Path) -> None:
    packs_dir.mkdir(parents=True, exist_ok=True)
    if preview.kind == "lesson":
        target = packs_dir / MY_LESSONS_ID
        (target / "lessons").mkdir(parents=True, exist_ok=True)
        if not (target / "pack.toml").exists():
            (target / "pack.toml").write_text(MY_LESSONS_META, encoding="utf-8")
        for rel, text in preview.files.items():
            (target / rel).write_text(text, encoding="utf-8")
        return

    # Write to a temporary folder first, then swap it in, so a failed
    # import never leaves a half-installed pack.
    target = packs_dir / preview.pack.id
    temp = packs_dir / f".installing-{preview.pack.id}"
    shutil.rmtree(temp, ignore_errors=True)
    for rel, text in preview.files.items():
        out = temp / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    shutil.rmtree(target, ignore_errors=True)
    temp.rename(target)


def remove_pack(pack_id: str, packs_dir: Path) -> None:
    target = packs_dir / pack_id
    if target.parent == packs_dir and target.is_dir():
        shutil.rmtree(target)


def make_pack(folder: Path, output: Path) -> Pack:
    """Validate a pack folder and zip it into a .pypack file."""
    files = read_pack_dir(folder)
    pack = load_pack_files(files)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, text in files.items():
            zf.writestr(rel, text)
    return pack
