import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from course.library import Library  # noqa: E402
from course.packs import (MY_LESSONS_ID, PackImportError, install, make_pack,  # noqa: E402
                          preview_import, remove_pack)

EXAMPLE = ROOT / "examples" / "loops_extra"


class PackTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.packs = self.tmp / "packs"
        self.packs.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def library(self):
        lib = Library(ROOT / "lessons", self.packs)
        lib.reload()
        return lib

    def zip_of(self, files: dict, name="test.pypack") -> Path:
        path = self.tmp / name
        with zipfile.ZipFile(path, "w") as zf:
            for rel, text in files.items():
                zf.writestr(rel, text)
        return path

    def example_files(self, prefix=""):
        files = {prefix + "pack.toml": (EXAMPLE / "pack.toml").read_text(encoding="utf-8")}
        for f in (EXAMPLE / "lessons").glob("*.toml"):
            files[f"{prefix}lessons/{f.name}"] = f.read_text(encoding="utf-8")
        return files

    def test_make_and_import_pack(self):
        pypack = self.tmp / "loops.pypack"
        make_pack(EXAMPLE, pypack)
        preview = preview_import(pypack, self.packs)
        self.assertEqual(preview.pack.id, "loops-extra")
        self.assertIsNone(preview.installed_version)
        install(preview, self.packs)
        lib = self.library()
        self.assertIsNotNone(lib.find("loops-extra:count-to-five"))
        # Importing again reports the installed version.
        self.assertEqual(preview_import(pypack, self.packs).installed_version, "1.0")

    def test_zip_of_folder_is_accepted(self):
        pypack = self.zip_of(self.example_files(prefix="loops_extra/"))
        self.assertEqual(preview_import(pypack, self.packs).pack.id, "loops-extra")

    def test_extra_files_ignored_and_not_written(self):
        files = self.example_files()
        files["../evil.txt"] = "x"
        files["lessons/readme.md"] = "x"
        install(preview_import(self.zip_of(files), self.packs), self.packs)
        written = sorted(p.relative_to(self.packs).as_posix() for p in self.packs.rglob("*") if p.is_file())
        self.assertEqual(written, ["loops-extra/lessons/count-to-five.toml",
                                   "loops-extra/lessons/list-total.toml",
                                   "loops-extra/pack.toml"])
        self.assertFalse((self.tmp / "evil.txt").exists())

    def test_invalid_lesson_blocks_import(self):
        files = self.example_files()
        files["lessons/bad.toml"] = 'id = "bad"\n'
        with self.assertRaises(PackImportError) as ctx:
            preview_import(self.zip_of(files), self.packs)
        self.assertTrue(any("bad.toml" in p for p in ctx.exception.problems))
        self.assertEqual(list(self.packs.iterdir()), [])

    def test_reserved_id_rejected(self):
        files = self.example_files()
        files["pack.toml"] = files["pack.toml"].replace('"loops-extra"', '"core"')
        with self.assertRaises(PackImportError):
            preview_import(self.zip_of(files), self.packs)

    def test_not_a_zip(self):
        bad = self.tmp / "bad.pypack"
        bad.write_text("hello")
        with self.assertRaises(PackImportError):
            preview_import(bad, self.packs)

    def test_single_lesson_goes_to_my_lessons(self):
        install(preview_import(EXAMPLE / "lessons" / "01_count.toml", self.packs), self.packs)
        lib = self.library()
        self.assertIsNotNone(lib.find(f"{MY_LESSONS_ID}:count-to-five"))
        self.assertEqual(lib.packs[-1].id, MY_LESSONS_ID)

    def test_remove_pack(self):
        install(preview_import(self.zip_of(self.example_files()), self.packs), self.packs)
        remove_pack("loops-extra", self.packs)
        self.assertIsNone(self.library().pack("loops-extra"))

    def test_broken_installed_pack_reported_not_crashing(self):
        broken = self.packs / "broken"
        broken.mkdir()
        (broken / "pack.toml").write_text("this is not toml")
        lib = self.library()
        self.assertTrue(lib.errors)
        self.assertIsNotNone(lib.pack("core"))


if __name__ == "__main__":
    unittest.main()
