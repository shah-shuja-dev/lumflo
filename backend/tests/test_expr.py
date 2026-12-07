"""Restricted expression evaluator tests (plan.md risk 10). Run with
`python backend/tests/test_expr.py`."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from engine.expr import ExprError, compile_expr, evaluate  # noqa: E402


def test_compare():
    assert evaluate("score > 0.8", {"score": 0.9}) is True
    assert evaluate("score > 0.8", {"score": 0.5}) is False


def test_eq_str():
    assert evaluate('label == "car"', {"label": "car"})
    assert not evaluate('label == "car"', {"label": "bus"})


def test_bool_and_or():
    assert evaluate('s > 0.5 and l == "car"', {"s": 0.9, "l": "car"})
    assert not evaluate('s > 0.5 and l == "car"', {"s": 0.9, "l": "bus"})
    assert evaluate('s > 0.9 or l == "car"', {"s": 0.1, "l": "car"})


def test_membership():
    assert evaluate('label in ("car", "truck")', {"label": "truck"})
    assert not evaluate('label in ("car",)', {"label": "bus"})


def test_arithmetic():
    assert evaluate("a + b * 2", {"a": 1, "b": 3}) == 7


def test_unknown_field_raises():
    try:
        evaluate("nope > 1", {})
    except ExprError:
        return
    raise AssertionError("expected ExprError for unknown field")


def test_rejects_dangerous():
    for bad in ['__import__("os")', 'open("x")', '(1).__class__',
                'a.b', 'a[0]', 'lambda: 1', '[x for x in y]']:
        try:
            compile_expr(bad)
        except ExprError:
            continue
        raise AssertionError(f"should have rejected: {bad!r}")


if __name__ == "__main__":
    n = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            n += 1
            print(f"  ok  {name}")
    print(f"{n} expr tests passed")
