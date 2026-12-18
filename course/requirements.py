"""`must_use` checks: does the learner's code use a required technique?

The code is only parsed (never run) to look for, e.g., a for loop.

Words a lesson can require:
- a structure: for, while, if, def, return, break, continue, fstring,
  try (try/except), raise, assert, comprehension (a list comprehension)
- any other name: the code must call it, e.g. "len" → len(...),
  "append" → something.append(...)
"""

import ast

STRUCTURES = {
    "for": (ast.For, "a for loop"),
    "while": (ast.While, "a while loop"),
    "if": (ast.If, "an if statement"),
    "def": (ast.FunctionDef, "a function (def)"),
    "return": (ast.Return, "return"),
    "break": (ast.Break, "break"),
    "continue": (ast.Continue, "continue"),
    "fstring": (ast.JoinedStr, 'an f-string (f"...")'),
    "try": ((ast.Try, ast.TryStar), "try / except"),
    "raise": (ast.Raise, "raise"),
    "assert": (ast.Assert, "assert"),
    "comprehension": (ast.ListComp, "a list comprehension ([... for ... in ...])"),
}


def is_valid_requirement(word) -> bool:
    return isinstance(word, str) and (word in STRUCTURES or word.isidentifier())


def describe(word: str) -> str:
    return STRUCTURES[word][1] if word in STRUCTURES else f"{word}()"


def _calls(node: ast.AST, name: str) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return ((isinstance(func, ast.Name) and func.id == name)
            or (isinstance(func, ast.Attribute) and func.attr == name))


def missing_requirements(code: str, words) -> list[str]:
    """Descriptions of the required techniques the code does not use."""
    if not words:
        return []
    try:
        nodes = list(ast.walk(ast.parse(code)))
    except SyntaxError:
        return []  # the test run reports syntax errors itself
    missing = []
    for word in words:
        if word in STRUCTURES:
            found = any(isinstance(n, STRUCTURES[word][0]) for n in nodes)
        else:
            found = any(_calls(n, word) for n in nodes)
        if not found:
            missing.append(describe(word))
    return missing
