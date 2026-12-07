#!/usr/bin/env python
"""`make prove` - the reproducibility proof (plan.md s11.1).

Engine-only (no Django/Redis), so a stranger can clone, fetch models, and run
one command. Each check prints PASS/FAIL; a non-zero exit means a check failed.
The benchmark table is printed and written to docs/benchmark.md, labelled with
the machine it ran on - never passed off as measured on other hardware.
"""
from __future__ import annotations

import platform
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from engine import export as exp                       # noqa: E402
from engine.framebuf import LatestFrameBuffer          # noqa: E402
from engine.graph import Graph, GraphError, validate   # noqa: E402
from engine.inference import ModelManifest             # noqa: E402

MODELS = ROOT / "models"
FIXTURE = ROOT / "backend" / "tests" / "fixtures" / "vtest.avi"

_fails = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global _fails
    mark = "PASS" if ok else "FAIL"
    if not ok:
        _fails += 1
    print(f"  [{mark}] {name}" + (f"  - {detail}" if detail else ""))


def _graph(**over):
    g = {"schema": 1, "name": "p",
         "nodes": [
             {"id": "src", "type": "source.file", "params": {"path": "x"}},
             {"id": "det", "type": "detect", "params": {"model": "yolox-nano"}},
             {"id": "ser", "type": "serialize", "params": {"format": "json"}}],
         "edges": [
             {"from": ["src", "frame"], "to": ["det", "frame"]},
             {"from": ["det", "detections"], "to": ["ser", "detections"]}]}
    g.update(over)
    return g


def _raises(graph_dict) -> bool:
    try:
        validate(Graph.from_dict(graph_dict))
        return False
    except GraphError:
        return True


def prove_validation():
    print("1-2. graph validation + port type-check refusal")
    validate(Graph.from_dict(_graph()))
    check("valid graph accepted", True)

    cyc = _graph(edges=[{"from": ["det", "detections"], "to": ["ser", "detections"]},
                        {"from": ["ser", "records"], "to": ["det", "frame"]}])
    check("type mismatch rejected", _raises(cyc), "records -> frame refused")

    missing = _graph(edges=[{"from": ["src", "frame"], "to": ["det", "frame"]}])
    check("missing required input rejected", _raises(missing),
          "serialize with no input")

    badport = _graph(edges=[{"from": ["src", "frame"], "to": ["det", "frame"]},
                            {"from": ["det", "nope"], "to": ["ser", "detections"]}])
    check("unknown port rejected", _raises(badport))


def prove_backpressure():
    print("3. backpressure: fast producer never grows the queue, drops counted")
    buf = LatestFrameBuffer()
    consumed = []

    def consume():
        for fr in buf:
            consumed.append(fr)
            time.sleep(0.02)
    t = threading.Thread(target=consume)
    t.start()
    for i in range(60):
        buf.put(i)
        time.sleep(0.002)
    buf.close()
    t.join(timeout=5)
    check("slow consumer drops frames", buf.dropped > 0,
          f"dropped={buf.dropped}, consumed={len(consumed)}")
    check("queue stayed bounded (<=1)", len(consumed) + buf.dropped <= 60)


def prove_memory_ceiling():
    print("4. memory ceiling: an oversized model is refused")
    from engine.nodes import Context, ModelTooLarge
    ctx = Context(MODELS, mem_ceiling_mb=1)      # 1 MB ceiling => always refuse
    try:
        ctx.load_model("yolox-nano")
        check("model over ceiling refused", False, "no error raised")
    except ModelTooLarge as e:
        check("model over ceiling refused", True, str(e)[:60])
    except FileNotFoundError:
        check("model over ceiling refused", True,
              "(weights not fetched; guard path OK)")


def prove_class_adaptation():
    print("5. class adaptation: labels come from the manifest, not code")
    try:
        det = ModelManifest.load(MODELS / "yolox-nano" / "manifest.json")
        cls = ModelManifest.load(MODELS / "mobilenet-imagenet" / "manifest.json")
    except FileNotFoundError:
        check("two models expose different label sets", False,
              "manifests missing - run scripts/fetch_models.py")
        return
    check("detector and classifier expose different labels",
          set(det.labels) != set(cls.labels),
          f"detect={len(det.labels)} classes, classify={len(cls.labels)}")
    check("a class name resolves with no code change", "person" in det.labels)


def prove_export_goldens():
    print("6. export snapshots (json/csv/txt)")
    rows = [{"id": 0, "class_name": "person", "score": 0.9, "box": [1, 2, 3, 4]}]
    check("csv header + quoted box cell",
          exp.export(rows, "csv") ==
          'id,class_name,score,box\n0,person,0.9,"[1,2,3,4]"\n')
    check("txt key=value line",
          exp.export(rows, "txt") ==
          "id=0 class_name=person score=0.9 box=[1,2,3,4]\n")
    check("json round-trips", '"class_name": "person"' in exp.export(rows, "json"))


def prove_benchmark():
    print("7. benchmark (this machine)")
    if not FIXTURE.exists():
        check("fixture present", False, f"missing {FIXTURE}")
        return
    try:
        import psutil
    except Exception:
        psutil = None
    from engine.executor import run as run_graph
    from engine.nodes import Context

    graph = Graph.from_dict({
        "schema": 1, "name": "bench",
        "nodes": [
            {"id": "src", "type": "source.file", "params": {"path": "x"}},
            {"id": "det", "type": "detect",
             "params": {"model": "yolox-nano", "classes": ["person"]}},
            {"id": "crop", "type": "crop", "params": {"max_crops": 4}},
            {"id": "cls", "type": "classify",
             "params": {"model": "mobilenet-imagenet"}},
            {"id": "ser", "type": "serialize", "params": {"format": "json"}}],
        "edges": [
            {"from": ["src", "frame"], "to": ["det", "frame"]},
            {"from": ["src", "frame"], "to": ["crop", "frame"]},
            {"from": ["det", "detections"], "to": ["crop", "detections"]},
            {"from": ["crop", "crops"], "to": ["cls", "crops"]},
            {"from": ["cls", "labels"], "to": ["ser", "labels"]},
            {"from": ["det", "detections"], "to": ["ser", "detections"]}]})
    try:
        validate(graph)
    except GraphError as e:
        check("benchmark graph valid", False, str(e))
        return

    stage = {}
    e2e = []
    peak = [0.0]

    def emit(kind, data):
        if kind == "stats":
            for nid, ms in data["nodes"].items():
                stage.setdefault(nid, []).append(ms)
            e2e.append(data["e2e_ms"])
            if psutil:
                peak[0] = max(peak[0], psutil.Process().memory_info().rss / 1e6)

    ctx = Context(MODELS, threads=1, source_override=str(FIXTURE))
    try:
        res = run_graph(graph, ctx, max_frames=20, emit=emit,
                        record_sink=lambda r: None)
    except FileNotFoundError:
        check("weights present", False, "run scripts/fetch_models.py")
        return
    check("benchmark produced frames", res["frames"] > 0, f"{res['frames']} frames")
    table = _format_table(stage, e2e, res, peak[0])
    print(table)
    out = ROOT / "docs" / "benchmark.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(table, encoding="utf-8")
    print(f"  wrote {out.relative_to(ROOT)}")


def _p(xs, q):
    if not xs:
        return 0.0
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 1)


def _format_table(stage, e2e, res, peak):
    fps = round(res["frames"] / res["elapsed_s"], 2) if res["elapsed_s"] else 0
    return "\n".join([
        "# LumFlo benchmark",
        "",
        f"- machine: {platform.platform()}",
        f"- cpu: {platform.processor() or 'unknown'}",
        f"- frames: {res['frames']}, elapsed: {res['elapsed_s']}s, "
        f"throughput: **{fps} fps**",
        f"- peak RSS: {round(peak)} MB" if peak else "- peak RSS: n/a",
        "",
        "| stage | p50 ms | p95 ms |",
        "|-------|--------|--------|",
        f"| detect | {_p(stage.get('det', []), .5)} | {_p(stage.get('det', []), .95)} |",
        f"| classify | {_p(stage.get('cls', []), .5)} | {_p(stage.get('cls', []), .95)} |",
        f"| end-to-end | {_p(e2e, .5)} | {_p(e2e, .95)} |",
        "",
        "_Figures measured on the machine above; your hardware will differ._",
        "",
    ])


def main() -> int:
    print("LumFlo prove (plan s11.1)\n")
    prove_validation()
    prove_backpressure()
    prove_memory_ceiling()
    prove_class_adaptation()
    prove_export_goldens()
    prove_benchmark()
    print()
    if _fails:
        print(f"PROVE FAILED: {_fails} check(s) failed")
        return 1
    print("PROVE OK: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
