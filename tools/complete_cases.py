"""Prints test cases for web/tests/complete.test.mjs: what the desktop app's
completion.suggest() gives for every lesson's code at every cursor position,
so the web copy (web/js/complete.js) can be checked against it."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from completion import suggest            # noqa: E402
from course.loader import load_pack_dir   # noqa: E402

EXTRA = [
    'name = "Ana"\nname.up',
    'words = input().split()\nwords.ap',
    'd = {"a": 1}\nd.',
    's = {1, 2}\ns.',
    'import math\nmath.s',
    'import random as rnd\nrandom.r',
    'for i, item in enumerate(xs):\n    it',
    'def area(width, height=2, *args):\n    wi',
    'class Dog:\n    pass\nD',
    'print("pri  # inside a string',
    '# pri',
    'x = 1\npr',
    'Pr',
    'from math import sqrt, floor as fl\nsq',
    'total = 0\ntotal += 1\nto',
    'a, b = 1, 2\n',
    'def ',
    'for ',
    "s = '''long\npri",
    'x = f"{pri',
]


def codes() -> list[str]:
    found = list(EXTRA)
    for folder in sorted((ROOT / "lessons").iterdir()):
        if not (folder / "pack.toml").exists():
            continue
        for lesson in load_pack_dir(folder, builtin=True).lessons:
            for i in range(lesson.variant_count):
                v = lesson.variant(i)
                found += [c for c in (v.starter_code, v.solution) if c]
    return list(dict.fromkeys(found))


cases = []
for code in codes():
    for pos in range(len(code) + 1):
        for forced in (False, True):
            prefix, items = suggest(code, pos, forced)
            cases.append([code, pos, forced, prefix,
                          [[s.text, s.kind, s.detail, s.call] for s in items]])
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(cases, ensure_ascii=False))
