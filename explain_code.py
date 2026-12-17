"""Plain-English explanations of beginner Python code, line by line.

explain_lines(code) -> [(line number, the line, explanation or "")]

Used when the learner asks to see a solution: each line comes with a short
sentence saying what it does. Rules cover what the course teaches
(variables, input, print, if/elif/else, loops, lists, dicts, functions);
anything else gets no explanation rather than a wrong one.
"""

import ast

COMPARE_WORDS = {ast.Eq: "is equal to", ast.NotEq: "is not equal to", ast.Lt: "is less than",
                 ast.LtE: "is at most", ast.Gt: "is greater than", ast.GtE: "is at least",
                 ast.In: "is in", ast.NotIn: "is not in"}
AUG_WORDS = {ast.Add: "Add {v} to {t}.", ast.Sub: "Take {v} away from {t}.",
             ast.Mult: "Multiply {t} by {v}.", ast.Div: "Divide {t} by {v}."}
METHOD_WORDS = {
    "append": "Add {a} to the end of the list {o}.",
    "remove": "Remove {a} from the list {o}.",
    "sort": "Put the list {o} in order.",
    "reverse": "Turn the list {o} around.",
    "insert": "Insert an item into the list {o}.",
    "pop": "Take the last item out of {o}.",
    "add": "Put {a} into the set {o}.",
}


class _Explainer:
    def __init__(self, code: str):
        self.code = code

    def src(self, node) -> str:
        return ast.get_source_segment(self.code, node) or "…"

    def value(self, node) -> str:
        """Describe an expression as a noun phrase."""
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                return f"the text {node.value!r}"
            return f"{node.value!r}"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            inner = node.args[0] if node.args else None
            is_input = isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "input"
            if name == "input":
                return "what the user types"
            if name == "int" and is_input:
                return "the whole number the user types"
            if name == "float" and is_input:
                return "the decimal number the user types"
            if name == "len" and inner is not None:
                return f"how many items {self.src(inner)} has"
            return f"the result of {self.src(node)}"
        if isinstance(node, ast.JoinedStr):
            return f"the text {self.src(node)} (an f-string, with the values filled in)"
        if isinstance(node, ast.BinOp):
            return f"the result of {self.src(node)}"
        if isinstance(node, ast.List):
            return "an empty list" if not node.elts else f"the list {self.src(node)}"
        if isinstance(node, ast.Dict):
            return "an empty dictionary" if not node.keys else f"the dictionary {self.src(node)}"
        if isinstance(node, ast.Name):
            return f"the value of {node.id}"
        if isinstance(node, ast.Compare | ast.BoolOp):
            return f"True or False: {self.condition(node)}"
        return self.src(node)

    def condition(self, node) -> str:
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE_WORDS:
            return f"{self.src(node.left)} {COMPARE_WORDS[type(node.ops[0])]} {self.src(node.comparators[0])}"
        return self.src(node)

    def loop_over(self, node) -> str:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range":
            a = [self.src(x) for x in node.args]
            if len(a) == 1:
                return f"each number from 0 up to {a[0]} (not including {a[0]})"
            if len(a) == 2:
                return f"each number from {a[0]} up to {a[1]} (not including {a[1]})"
            if len(a) == 3:
                return f"the numbers from {a[0]} up to {a[1]}, counting in steps of {a[2]}"
        return f"each item in {self.src(node)}"

    def statement(self, node, line_text: str) -> str:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = self.src(node.targets[0])
            if isinstance(node.targets[0], ast.Subscript):
                return f"Put {self.value(node.value)} into {target}."
            return f"Store {self.value(node.value)} in the variable {target}."
        if isinstance(node, ast.AugAssign) and type(node.op) in AUG_WORDS:
            return AUG_WORDS[type(node.op)].format(v=self.src(node.value), t=self.src(node.target))
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            if isinstance(call.func, ast.Name) and call.func.id == "print":
                if not call.args:
                    return "Print an empty line."
                shown = ", ".join(self.src(a) for a in call.args)
                return f"Show {shown} on the screen."
            if isinstance(call.func, ast.Attribute) and call.func.attr in METHOD_WORDS:
                arg = self.src(call.args[0]) if call.args else ""
                return METHOD_WORDS[call.func.attr].format(a=arg, o=self.src(call.func.value))
            return f"Run {self.src(call)}."
        if isinstance(node, ast.If):
            if line_text.lstrip().startswith("elif"):
                return f"Otherwise, check whether {self.condition(node.test)}; if so, run the indented lines below."
            return f"Check whether {self.condition(node.test)}. The indented lines below run only if it is true."
        if isinstance(node, ast.For):
            return (f"Repeat the indented lines for {self.loop_over(node.iter)}. "
                    f"Each time, {self.src(node.target)} holds the current one.")
        if isinstance(node, ast.While):
            return f"Keep repeating the indented lines as long as {self.condition(node.test)}."
        if isinstance(node, ast.FunctionDef):
            params = [a.arg for a in node.args.args]
            takes = f" that takes {', '.join(params)}" if params else ""
            return f"Make a function called {node.name}{takes}. Its body is the indented lines below."
        if isinstance(node, ast.Return):
            return "Give back " + (self.src(node.value) if node.value else "nothing") + " as the function's answer."
        if isinstance(node, ast.Break):
            return "Leave the loop straight away."
        if isinstance(node, ast.Continue):
            return "Skip the rest of this time round the loop and go to the next one."
        if isinstance(node, ast.Pass):
            return "Do nothing (a placeholder)."
        if isinstance(node, ast.Import | ast.ImportFrom):
            return "Make a module's tools available."
        return ""


def explain_lines(code: str) -> list[tuple[int, str, str]]:
    lines = code.splitlines()
    result = {i: "" for i in range(1, len(lines) + 1)}
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return [(i, line, "") for i, line in enumerate(lines, 1)]
    ex = _Explainer(code)
    for node in ast.walk(tree):
        if isinstance(node, ast.stmt) and hasattr(node, "lineno") and not result.get(node.lineno):
            result[node.lineno] = ex.statement(node, lines[node.lineno - 1])
    for i, line in enumerate(lines, 1):
        if line.strip() == "else:":
            result[i] = "Otherwise (when the conditions above were all false), run the indented lines below."
    return [(i, line, result[i]) for i, line in enumerate(lines, 1)]
