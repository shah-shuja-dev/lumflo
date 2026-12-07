"""Graph validator tests (plan.md 11.1 #1-2). Plain asserts, no framework:
run with `python backend/tests/test_validate.py`. No onnxruntime needed."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from engine.graph import Graph, GraphError, validate  # noqa: E402

SRC = {"id": "src", "type": "source.file", "params": {"path": "x.mp4"}}
DET = {"id": "det", "type": "detect", "params": {"model": "m"}}
SER = {"id": "ser", "type": "serialize", "params": {"format": "json"}}


def _g(nodes, edges):
    return Graph.from_dict({"schema": 1, "name": "t",
                            "nodes": nodes, "edges": edges})


def _expect(make, needle):
    try:
        validate(make())
    except GraphError as e:
        assert needle in str(e).lower(), f"{needle!r} not in {e!r}"
    else:
        raise AssertionError(f"expected GraphError containing {needle!r}")


def test_valid():
    g = _g([SRC, DET, SER],
           [{"from": ["src", "frame"], "to": ["det", "frame"]},
            {"from": ["det", "detections"], "to": ["ser", "detections"]}])
    assert validate(g) is g


def test_schema():
    _expect(lambda: Graph.from_dict(
        {"schema": 2, "nodes": [SRC], "edges": []}), "schema")


def test_unknown_type():
    _expect(lambda: _g([{"id": "a", "type": "bogus", "params": {}}], []),
            "unknown type")


def test_duplicate_id():
    _expect(lambda: _g([SRC, SRC], []), "duplicate")


def test_no_source():
    _expect(lambda: _g([DET, SER],
            [{"from": ["det", "detections"], "to": ["ser", "detections"]}]),
            "source")


def test_missing_param():
    _expect(lambda: _g(
        [SRC, {"id": "det", "type": "detect", "params": {}}, SER],
        [{"from": ["src", "frame"], "to": ["det", "frame"]},
         {"from": ["det", "detections"], "to": ["ser", "detections"]}]),
        "missing param")


def test_required_input():
    _expect(lambda: _g([SRC, DET, SER],
            [{"from": ["det", "detections"], "to": ["ser", "detections"]}]),
            "needs input")


def test_bad_port():
    _expect(lambda: _g([SRC, DET, SER],
            [{"from": ["src", "frame"], "to": ["det", "nope"]}]),
            "input port")


def test_type_mismatch():
    _expect(lambda: _g([SRC, SER],
            [{"from": ["src", "frame"], "to": ["ser", "detections"]}]),
            "type mismatch")


def test_double_wire():
    _expect(lambda: _g([SRC, DET, SER],
            [{"from": ["src", "frame"], "to": ["det", "frame"]},
             {"from": ["src", "frame"], "to": ["det", "frame"]},
             {"from": ["det", "detections"], "to": ["ser", "detections"]}]),
            "more than once")


def test_cycle():
    f1 = {"id": "f1", "type": "filter", "params": {"condition": "score > 0"}}
    f2 = {"id": "f2", "type": "filter", "params": {"condition": "score > 0"}}
    _expect(lambda: _g([SRC, DET, f1, f2, SER],
            [{"from": ["src", "frame"], "to": ["det", "frame"]},
             {"from": ["det", "detections"], "to": ["ser", "detections"]},
             {"from": ["f1", "out"], "to": ["f2", "in"]},
             {"from": ["f2", "out"], "to": ["f1", "in"]}]),
            "cycle")


def test_filter_detections_source_valid():
    f = {"id": "f", "type": "filter", "params": {"condition": "score > 0.8"}}
    g = _g([SRC, DET, f, SER],
           [{"from": ["src", "frame"], "to": ["det", "frame"]},
            {"from": ["det", "detections"], "to": ["f", "in"]},
            {"from": ["f", "out"], "to": ["ser", "detections"]}])
    assert validate(g) is g


def test_filter_labels_source_valid():
    # the plan's own `label == "no hat"` style filter on classifier labels
    crop = {"id": "crop", "type": "crop", "params": {}}
    cls = {"id": "cls", "type": "classify", "params": {"model": "m"}}
    f = {"id": "f", "type": "filter", "params": {"condition": 'label == "x"'}}
    g = _g([SRC, DET, crop, cls, f, SER],
           [{"from": ["src", "frame"], "to": ["det", "frame"]},
            {"from": ["src", "frame"], "to": ["crop", "frame"]},
            {"from": ["det", "detections"], "to": ["crop", "detections"]},
            {"from": ["crop", "crops"], "to": ["cls", "crops"]},
            {"from": ["cls", "labels"], "to": ["f", "in"]},
            {"from": ["f", "out"], "to": ["ser", "labels"]}])
    assert validate(g) is g


def test_filter_rejects_frame():
    f = {"id": "f", "type": "filter", "params": {"condition": "x > 0"}}
    _expect(lambda: _g([SRC, f, SER],
            [{"from": ["src", "frame"], "to": ["f", "in"]},
             {"from": ["f", "out"], "to": ["ser", "detections"]}]),
            "detections or labels")


if __name__ == "__main__":
    n = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            n += 1
            print(f"  ok  {name}")
    print(f"{n} validator tests passed")
