"""End-to-end engine test (plan.md 11.1): run people-count on the CC clip,
assert real records and that all three exporters produce output.

Needs onnxruntime + model weights (scripts/fetch_models.py) and the clip
(scripts/fetch_sample_clip.py). If either is missing it SKIPS (exit 0) rather
than failing, so a fresh checkout that hasn't fetched assets stays green.
Run: python backend/tests/test_e2e.py
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))   # backend/
ROOT = HERE.parents[2]                      # repo root

from engine import export                       # noqa: E402
from engine.executor import run                 # noqa: E402
from engine.graph import Graph, validate        # noqa: E402
from engine.nodes import Context                 # noqa: E402

CLIP = ROOT / "backend" / "tests" / "fixtures" / "vtest.avi"
MODELS = ROOT / "models"
WF = ROOT / "workflows" / "people-count.json"


def _ready() -> bool:
    return (CLIP.exists()
            and (MODELS / "yolox-nano" / "yolox-nano.onnx").exists()
            and (MODELS / "mobilenet-imagenet" / "mobilenet-imagenet.onnx").exists())


def test_e2e():
    g = Graph.load(WF)
    validate(g)
    ctx = Context(MODELS, threads=1, source_override=str(CLIP))
    result = run(g, ctx, max_frames=5)
    assert result["frames"] == 5, result
    recs = result["records"]
    assert len(recs) > 0, "no records produced"
    r = recs[0]
    assert r["class_name"] == "person", r
    assert {"id", "label", "box", "frame_id"} <= set(r), r
    assert any(x.get("label") for x in recs), "no row got a classifier label"
    for fmt in ("json", "csv", "txt"):
        assert export.export(recs, fmt).strip(), f"{fmt} export empty"
    print(f"e2e: {result['frames']} frames, {len(recs)} records, "
          f"{result['elapsed_s']}s; json/csv/txt non-empty")


if __name__ == "__main__":
    if not _ready():
        print("SKIP e2e: run scripts/fetch_models.py and "
              "scripts/fetch_sample_clip.py first")
        raise SystemExit(0)
    test_e2e()
    print("1 e2e test passed")
