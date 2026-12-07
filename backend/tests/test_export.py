"""Exporter golden tests (plan.md 11.1 #6). Run with
`python backend/tests/test_export.py`. No onnxruntime needed."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from engine.export import export, to_csv, to_json, to_txt  # noqa: E402

RECS = [
    {"id": 0, "class_name": "car", "score": 0.91,
     "label": "sports car", "box": [1, 2, 3, 4]},
    {"id": 1, "class_name": "truck", "score": 0.8,
     "label": "trailer truck", "box": [5, 6, 7, 8]},
]

CSV_GOLD = (
    "id,class_name,score,label,box\n"
    '0,car,0.91,sports car,"[1,2,3,4]"\n'
    '1,truck,0.8,trailer truck,"[5,6,7,8]"\n'
)
TXT_GOLD = (
    "id=0 class_name=car score=0.91 label=sports car box=[1,2,3,4]\n"
    "id=1 class_name=truck score=0.8 label=trailer truck box=[5,6,7,8]\n"
)
TXT_TMPL_GOLD = "car:sports car\ntruck:trailer truck\n"


def test_json_roundtrip_and_determinism():
    out = to_json(RECS)
    assert json.loads(out) == RECS
    assert out.endswith("\n")
    assert to_json(RECS) == out            # deterministic
    # keys are sorted
    first = out.index('"box"'), out.index('"class_name"'), out.index('"score"')
    assert list(first) == sorted(first)


def test_csv_golden():
    assert to_csv(RECS) == CSV_GOLD


def test_txt_golden():
    assert to_txt(RECS) == TXT_GOLD


def test_txt_template_golden():
    assert to_txt(RECS, "{class_name}:{label}") == TXT_TMPL_GOLD


def test_empty():
    assert to_csv([]) == ""
    assert to_txt([]) == ""
    assert to_json([]) == "[]\n"


def test_export_dispatch_and_unknown():
    assert export(RECS, "csv") == CSV_GOLD
    assert export(RECS, "JSON") == to_json(RECS)
    try:
        export(RECS, "xml")
    except ValueError:
        return
    raise AssertionError("expected ValueError for unknown format")


if __name__ == "__main__":
    n = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            n += 1
            print(f"  ok  {name}")
    print(f"{n} export tests passed")
