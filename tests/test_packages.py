"""Packages: name checking, search, and a real environment that learner code can use."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import package_info
import packages
from runner import default_python


class PackageInfoTests(unittest.TestCase):
    def test_only_plain_names_are_accepted(self):
        self.assertEqual(package_info.clean_name("  requests "), "requests")
        for bad in ("", "-r x.txt", "--index-url=x", "https://x.com/a.whl", "../a", "a b", "a;b"):
            self.assertEqual(package_info.clean_name(bad), "", bad)

    def test_search(self):
        self.assertEqual(package_info.search("reque")[0]["name"], "requests")
        self.assertIn("openpyxl", [p["name"] for p in package_info.search("excel")])


class EnvironmentTests(unittest.TestCase):
    def test_learner_code_uses_the_environment(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"PYTUTOR_DATA_DIR": tmp}):
            self.assertIsNone(packages.env_python())
            self.assertEqual(packages.installed(), [])
            python = packages.ensure_env()
            self.assertEqual(default_python(), python)
            (packages._site_packages() / "tutor_demo.py").write_text("VALUE = 42\n", encoding="utf-8")
            done = subprocess.run([python, "-I", "-c", "import tutor_demo, PySide6; print(tutor_demo.VALUE)"],
                                  capture_output=True, text=True)
            self.assertEqual(done.stdout.strip(), "42", done.stderr)
            self.assertTrue(Path(python).exists())


if __name__ == "__main__":
    unittest.main()
