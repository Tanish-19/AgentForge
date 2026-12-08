"""Restricted expression and collection processing for the text CodeAgent profile."""

import ast

from smolagents.local_python_executor import LocalPythonExecutor

CALLS = frozenset({
    "read_fixture", "final_answer", "print", "int", "float", "str", "bool", "len", "sum",
    "min", "max", "sorted", "abs", "round", "list", "dict", "tuple", "set", "enumerate",
    "zip", "all", "any", "reversed",
})
METHODS = frozenset({"split", "splitlines", "strip", "lower", "upper", "get",
                     "append", "add", "count", "startswith", "endswith", "fromkeys"})
SYNTAX = (
    ast.Module, ast.Expr, ast.Assign, ast.AugAssign, ast.Name, ast.Load, ast.Store, ast.Constant,
    ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Subscript, ast.Slice, ast.Call, ast.Attribute,
    ast.keyword, ast.If, ast.IfExp, ast.For, ast.Break, ast.Continue, ast.Pass, ast.ListComp,
    ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.comprehension, ast.Compare, ast.Eq,
    ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Is, ast.IsNot,
    ast.BinOp, ast.Add, ast.Sub, ast.Div, ast.FloorDiv, ast.Mult,
    ast.UnaryOp, ast.UAdd, ast.USub, ast.Not, ast.BoolOp, ast.And, ast.Or,
)


def check_program(code: str) -> None:
    if len(code.encode()) > 4096:
        raise ValueError("Python action exceeds the size limit")
    nodes = list(ast.walk(ast.parse(code)))
    if len(nodes) > 256:
        raise ValueError("Python action has too many syntax nodes")
    for node in nodes:
        if not isinstance(node, SYNTAX):
            raise ValueError("Python action uses syntax outside the allowed subset")
        if isinstance(node, ast.Name) and (node.id.startswith("_") or
                isinstance(node.ctx, ast.Store) and node.id in CALLS):
            raise ValueError("Python action uses a reserved name")
        if isinstance(node, ast.Attribute) and (node.attr not in METHODS or not isinstance(node.ctx, ast.Load)):
            raise ValueError("Python action uses a disallowed attribute")
        if isinstance(node, ast.Call):
            target = node.func
            if not (isinstance(target, ast.Name) and target.id in CALLS or
                    isinstance(target, ast.Attribute) and target.attr in METHODS):
                raise ValueError("Python action uses a disallowed call")
        if isinstance(node, ast.keyword) and node.arg is None:
            raise ValueError("Keyword unpacking is unavailable")
        if isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(node.op, ast.Mult):
            operands = [node.left, node.right] if isinstance(node, ast.BinOp) else []
            if not operands or not all(isinstance(part, ast.Constant) and type(part.value) in {int, float}
                                       for part in operands):
                raise ValueError("Only literal arithmetic multiplication is allowed")
        if isinstance(node, ast.Constant):
            if type(node.value) in {str, bytes} and len(node.value) > 2048:
                raise ValueError("Python literal is too large")
            if type(node.value) in {int, float} and not -100_000 <= node.value <= 100_000:
                raise ValueError("Python numeric literal is out of range")


class RestrictedExecutor(LocalPythonExecutor):
    """Stock AST interpreter with a narrower host-side syntax and tool allowlist."""

    def __init__(self, ledger):
        super().__init__([], max_print_outputs_length=2048, timeout_seconds=2)
        self.ledger = ledger
        self.last_error = None
        self.authorized_imports = []

    def send_tools(self, tools):
        if set(tools) != {"read_fixture", "final_answer"}:
            raise ValueError("Unexpected executable tool set")
        super().send_tools(tools)
        self.static_tools = {name: value for name, value in self.static_tools.items() if name in CALLS}

    def __call__(self, code_action):
        self.last_error = None
        self.ledger.start_tool("python_interpreter")
        try:
            check_program(code_action)
        except (ValueError, SyntaxError):
            self.last_error = "restricted_syntax"
            raise
        try:
            return super().__call__(code_action)
        except Exception:
            self.last_error = "interpreter_error"
            raise
