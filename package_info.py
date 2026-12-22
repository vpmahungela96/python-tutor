"""Finding Python packages. Used by the desktop app and the web version (no Qt, no network).

PyPI has no search service that apps can use, so search looks through the
popular packages below; any other package can be looked up by its exact name.
"""

import json
import re

PYPI_URL = "https://pypi.org/pypi/{name}/json"

POPULAR = {
    "arrow": "Easier dates and times",
    "beautifulsoup4": "Read data out of web pages (import bs4)",
    "black": "Formats your code neatly",
    "colorama": "Coloured text in the terminal",
    "emoji": "Use emoji by name",
    "faker": "Makes up names, addresses and other test data",
    "flask": "Small web apps",
    "matplotlib": "Graphs and charts",
    "networkx": "Networks and graphs of connected points",
    "numpy": "Fast maths on lists of numbers",
    "openpyxl": "Read and write Excel files",
    "pandas": "Tables of data",
    "pillow": "Work with pictures (import PIL)",
    "pygame": "Simple games",
    "pytest": "Test your code",
    "python-dateutil": "Extra date tools (import dateutil)",
    "pyyaml": "Read and write YAML files (import yaml)",
    "qrcode": "Make QR codes",
    "requests": "Get data from the internet",
    "rich": "Colours and tables in the terminal",
    "ruff": "Checks and formats code",
    "scikit-learn": "Machine learning (import sklearn)",
    "scipy": "Science and engineering maths",
    "seaborn": "Nicer statistics graphs",
    "sympy": "Algebra and calculus with symbols",
    "tabulate": "Print neat tables",
    "tqdm": "Progress bars",
}

_NAME = re.compile(r"[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?")


def clean_name(text: str) -> str:
    """The package name in text, or "" if it isn't a plain name (no options, links or paths)."""
    name = str(text).strip()
    return name if _NAME.fullmatch(name) else ""


def search(query: str) -> list[dict]:
    """Popular packages matching query: names that start with it come first."""
    q = str(query).strip().lower()
    found = [n for n, about in POPULAR.items() if q in n or q in about.lower()]
    found.sort(key=lambda n: (not n.startswith(q), q not in n, n))
    return [{"name": n, "summary": POPULAR[n]} for n in found]


def parse_info(text: str) -> dict:
    """Name, version and description from PyPI's answer about one package."""
    info = json.loads(text)["info"]
    return {"name": info["name"], "version": info["version"], "summary": info.get("summary") or ""}
