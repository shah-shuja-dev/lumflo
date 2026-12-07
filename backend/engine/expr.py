"""Restricted expression evaluator for filter conditions and computed fields.

Imported workflow JSON is a trust boundary (plan.md section 5.3, risk 10), so
this never uses eval()/exec(). It parses with ast in 'eval' mode and walks an
allow-list of node and operator types over names bound from a record dict:
no calls, no attribute access, no subscripting, no imports, no I/O.

    evaluate('score > 0.8 and label == "car"', {"score": 0.9, "label": "car"})
"""
from __future__ import annotations

import ast
import operator

_BIN = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.Pow: operator.pow,
}
_CMP = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne,
    ast.Lt: operator.lt, ast.LtE: operator.le,
    ast.Gt: operator.gt, ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
}
_UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Not: operator.not_}

# Structural nodes that may appear in an allowed expression.
_OK_NODES = (
    ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare,
    ast.Constant, ast.Name, ast.Load, ast.Tuple, ast.List,
)
_OK_OPS = tuple(_BIN) + tuple(_CMP) + tuple(_UNARY) + (ast.And, ast.Or)


class ExprError(ValueError):
    """Raised for a syntactically or structurally disallowed expression."""


def compile_expr(src: str) -> ast.AST:
    """Parse and validate; return the AST body. Raises ExprError if unsafe."""
    try:
        tree = ast.parse(src, mode="eval")
    except SyntaxError as e:
        raise ExprError(f"bad expression {src!r}: {e.msg}")
    for node in ast.walk(tree):
        if not isinstance(node, _OK_NODES + _OK_OPS):
            raise ExprError(
                f"disallowed in expression {src!r}: {type(node).__name__}")
    return tree.body


def evaluate(expr: str | ast.AST, env: dict):
    """Evaluate a condition/expression against a record dict (env)."""
    node = expr if isinstance(expr, ast.AST) else compile_expr(expr)
    return _ev(node, env)


def _ev(n: ast.AST, env: dict):
    if isinstance(n, ast.Constant):
        return n.value
    if isinstance(n, ast.Name):
        if n.id in env:
            return env[n.id]
        raise ExprError(f"unknown field {n.id!r}")
    if isinstance(n, ast.BoolOp):
        if isinstance(n.op, ast.And):
            r = True
            for v in n.values:
                r = _ev(v, env)
                if not r:
                    return r
            return r
        r = False
        for v in n.values:
            r = _ev(v, env)
            if r:
                return r
        return r
    if isinstance(n, ast.UnaryOp):
        return _UNARY[type(n.op)](_ev(n.operand, env))
    if isinstance(n, ast.BinOp):
        return _BIN[type(n.op)](_ev(n.left, env), _ev(n.right, env))
    if isinstance(n, ast.Compare):
        left = _ev(n.left, env)
        for op, comp in zip(n.ops, n.comparators):
            right = _ev(comp, env)
            if not _CMP[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(n, (ast.Tuple, ast.List)):
        return [_ev(e, env) for e in n.elts]
    raise ExprError(f"unsupported expression element: {type(n).__name__}")
