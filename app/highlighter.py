"""Python syntax colouring, matching VS Code (colours per theme in theme.py).

One tokenizer is shared by everything that shows code:
    PythonHighlighter      - the code editor
    colour_code_block()    - ```python blocks in lessons, AI answers, the reference
    code_lines_html()      - code shown as HTML (the solution dialog)

Token kinds map to theme colours of the same name:
    control   if, for, while, return, import, try ...        (purple)
    keyword   def, class, and, or, not, in, is, True, None, global,
              f-string prefix and its { } braces              (blue)
    operator  = + - * / < > ...
    function  print(...), my_func(...), def name, decorators  (yellow)
    class     int, str, list, ValueError, class names, Capitalised(...)  (teal)
    variable  every other name, including self and parameters (light blue)
    string, escape (\\n inside a string), comment, number
"""

import builtins
import html
import keyword
import re

from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QTextCursor

from .theme import theme

CONTROL = {"if", "elif", "else", "for", "while", "break", "continue", "return", "import",
           "from", "as", "try", "except", "finally", "raise", "with", "yield", "pass",
           "await", "assert", "del", "match", "case"}
KEYWORDS = set(keyword.kwlist) - CONTROL
BUILTIN_TYPES = {n for n in dir(builtins) if not n.startswith("_") and isinstance(getattr(builtins, n), type)}
BUILTIN_FUNCS = {n for n in dir(builtins) if not n.startswith("_") and n not in BUILTIN_TYPES
                 and callable(getattr(builtins, n))}
KINDS = ("control", "keyword", "operator", "function", "class", "variable", "string", "escape", "comment", "number")

# Block states for triple-quoted strings that span several lines.
NORMAL, IN_TRIPLE_SINGLE, IN_TRIPLE_DOUBLE = 0, 1, 2

_STRING_START = re.compile(r"(?i)(rb|br|fr|rf|[rbfu])?('''|\"\"\"|'|\")")
_IDENT = re.compile(r"[A-Za-z_]\w*")
_OPERATOR = re.compile(r"[-+*/%=<>!&|^~]+")    # keyword.operator in VS Code; ( ) , : stay plain
_NUMBER = re.compile(r"0[xXoObB][\da-fA-F_]+|(\d[\d_]*\.?[\d_]*|\.\d[\d_]*)([eE][+-]?\d+)?[jJ]?")
_DEF_BEFORE = re.compile(r"(?:^|\W)(def|class)\s+$")
_MODULE_BEFORE = re.compile(r"^\s*import\s+[\w.\s,]*$|(?:^|\W)from\s+[\w.]*$")


def _is_ident_char(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _field_bounds(text: str, j: int, n: int) -> tuple[int, int]:
    """For the f-string field whose '{' is at j: (end of the expression, index of the '}').

    The expression ends where a top-level :format or !conversion starts. The '}'
    index is n when the field is not closed before n.
    """
    depth, k, expr_end = 0, j + 1, None
    while k < n:
        c = text[k]
        if c in "'\"":
            close = text.find(c, k + 1, n)
            k = n if close == -1 else close + 1
            continue
        if c in "([{":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif c == "}":
            if depth == 0:
                break
            depth -= 1
        elif c in ":!" and depth == 0 and expr_end is None and not text.startswith("!=", k):
            expr_end = k
        k += 1
    return (k if expr_end is None else expr_end), k


def _skip_field(text: str, j: int) -> int:
    """From the '{' of an f-string field at j, the index just after its '}' (or the line end)."""
    return min(_field_bounds(text, j, len(text))[1] + 1, len(text))


def _name_kind(text: str, start: int, end: int, name: str) -> str:
    if name in CONTROL:
        return "control"
    if name in KEYWORDS:
        return "keyword"
    before = text[:start]
    m = _DEF_BEFORE.search(before)
    if m:
        return "function" if m.group(1) == "def" else "class"
    if _MODULE_BEFORE.search(before):
        return "class"                          # import math / from os.path import ...
    if before.rstrip().endswith("@"):
        return "function"                       # decorator
    after = text[end:].lstrip()
    attribute = before.endswith(".")
    if after.startswith("("):
        return "class" if name in BUILTIN_TYPES or name[0].isupper() else "function"
    if not attribute and name in BUILTIN_TYPES:
        return "class"
    if name[0].isupper() and not name.isupper():
        return "class"                          # Dog, Animal (but not CONSTANTS)
    if not attribute and name in BUILTIN_FUNCS:
        return "function"
    return "variable"


def _string_body(toks: list, text: str, start: int, end: int, raw: bool, fstring: bool) -> None:
    """Tokens for the inside of a string, text[start:end]."""
    j = run = start

    def flush(upto):
        if upto > run:
            toks.append((run, upto - run, "string"))

    while j < end:
        ch = text[j]
        if ch == "\\" and not raw and j + 1 < end:
            flush(j)
            toks.append((j, 2, "escape"))
            j += 2
            run = j
            continue
        if fstring and ch in "{}":
            if text.startswith(ch * 2, j):
                j += 2                          # {{ or }} is a literal brace
                continue
            if ch == "}":
                j += 1
                continue
            expr_end, k = _field_bounds(text, j, end)
            flush(j)
            toks.append((j, 1, "keyword"))
            inner, _ = tokenize_line(text[j + 1:expr_end])
            toks.extend((j + 1 + s, n, kind) for s, n, kind in inner)
            if expr_end < k:
                toks.append((expr_end, k - expr_end, "string"))
            if k < end:
                toks.append((k, 1, "keyword"))
            j = k + 1
            run = j
            continue
        j += 1
    flush(end)


def tokenize_line(text: str, state: int = NORMAL) -> tuple[list[tuple[int, int, str]], int]:
    """Colour one line. Returns ([(start, length, kind), ...], state for the next line)."""
    toks: list[tuple[int, int, str]] = []
    n = len(text)
    i = 0
    if state in (IN_TRIPLE_SINGLE, IN_TRIPLE_DOUBLE):
        quote = "'''" if state == IN_TRIPLE_SINGLE else '"""'
        end = text.find(quote)
        if end == -1:
            _string_body(toks, text, 0, n, False, False)
            return toks, state
        _string_body(toks, text, 0, end, False, False)
        toks.append((end, 3, "string"))
        i = end + 3

    while i < n:
        ch = text[i]
        if ch == "#":
            toks.append((i, n - i, "comment"))
            break
        m = _STRING_START.match(text, i)
        if m and (i == 0 or not _is_ident_char(text[i - 1])):
            prefix, quote = (m.group(1) or ""), m.group(2)
            if prefix:
                toks.append((i, len(prefix), "keyword"))    # VS Code colours f/r/b like a keyword
            q_start, body = i + len(prefix), m.end()
            toks.append((q_start, len(quote), "string"))
            raw, fstr = "r" in prefix.lower(), "f" in prefix.lower()
            if len(quote) == 3:
                end = text.find(quote, body)
            else:
                j = body
                while j < n and text[j] != quote:
                    if text[j] == "\\":
                        j += 2
                    elif fstr and text[j] == "{" and not text.startswith("{{", j):
                        j = _skip_field(text, j)      # f"{d["k"]}" is fine since Python 3.12
                    else:
                        j += 1 + (fstr and text.startswith("{{", j))
                end = j if j < n else -1
            _string_body(toks, text, body, n if end == -1 else end, raw, fstr)
            if end == -1:
                if len(quote) == 3:
                    return toks, IN_TRIPLE_SINGLE if quote == "'''" else IN_TRIPLE_DOUBLE
                break                                     # unclosed string: coloured to the end
            toks.append((end, len(quote), "string"))
            i = end + len(quote)
            continue
        if ch.isdigit() or (ch == "." and i + 1 < n and text[i + 1].isdigit()):
            m = _NUMBER.match(text, i)
            toks.append((i, m.end() - i, "number"))
            i = m.end()
            continue
        m = _OPERATOR.match(text, i)
        if m:
            toks.append((i, m.end() - i, "operator"))
            i = m.end()
            continue
        m = _IDENT.match(text, i)
        if m:
            toks.append((i, m.end() - i, _name_kind(text, i, m.end(), m.group())))
            i = m.end()
            continue
        i += 1
    return toks, NORMAL


def tokenize(code: str) -> list[list[tuple[int, int, str]]]:
    """Tokens for each line of a whole program."""
    state, result = NORMAL, []
    for line in code.split("\n"):
        toks, state = tokenize_line(line, state)
        result.append(toks)
    return result


def _formats() -> dict[str, QTextCharFormat]:
    formats = {}
    for kind in KINDS:
        f = QTextCharFormat()
        f.setForeground(QColor(theme.hex(kind)))
        formats[kind] = f
    return formats


class PythonHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.formats = _formats()
        theme.changed.connect(self._on_theme_changed)

    def _on_theme_changed(self) -> None:
        self.formats = _formats()
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        state = self.previousBlockState()
        toks, new_state = tokenize_line(text, state if state >= 0 else NORMAL)
        for start, length, kind in toks:
            self.setFormat(start, length, self.formats[kind])
        self.setCurrentBlockState(new_state)


def colour_code_block(blocks) -> None:
    """Colour consecutive QTextBlocks that hold one piece of Python code."""
    formats = _formats()
    state = NORMAL
    for block in blocks:
        toks, state = tokenize_line(block.text(), state)
        cursor = QTextCursor(block)
        for start, length, kind in toks:
            cursor.setPosition(block.position() + start)
            cursor.setPosition(block.position() + start + length, QTextCursor.KeepAnchor)
            cursor.mergeCharFormat(formats[kind])


def code_lines_html(lines: list[str]) -> list[str]:
    """Each line of a program as coloured HTML (spans), keeping strings that span lines right."""
    state, out = NORMAL, []
    for line in lines:
        toks, state = tokenize_line(line, state)
        parts, pos = [], 0
        for start, length, kind in toks:
            parts.append(html.escape(line[pos:start]))
            parts.append(f"<span style='color:{theme.hex(kind)}'>"
                         f"{html.escape(line[start:start + length])}</span>")
            pos = start + length
        parts.append(html.escape(line[pos:]))
        out.append("".join(parts))
    return out
