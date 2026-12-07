"""lumflo CLI: `lumflo run workflow.json --source clip.mp4` and `lumflo validate`.

Validate works without onnxruntime; run imports the executor lazily so a bad
graph is rejected before any heavy import. See plan.md sections 11 and 18.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import export as exp
from .graph import Graph, GraphError, validate


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="lumflo")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run", help="run a workflow and export its records")
    pr.add_argument("workflow")
    pr.add_argument("--source", help="override every source node's path")
    pr.add_argument("--models-dir", default="models")
    pr.add_argument("--threads", type=int, default=1)
    pr.add_argument("--out-dir", default=".")
    pr.add_argument("--max-frames", type=int)
    pr.add_argument("--formats",
                    help="comma list (json,csv,txt) overriding serialize formats")

    pv = sub.add_parser("validate", help="validate a workflow and exit")
    pv.add_argument("workflow")

    a = ap.parse_args(argv)

    try:
        g = Graph.load(a.workflow)
        validate(g)
    except (GraphError, FileNotFoundError, ValueError) as e:
        print(f"invalid workflow: {e}", file=sys.stderr)
        return 2

    if a.cmd == "validate":
        print("workflow OK")
        return 0

    from .executor import run as run_graph
    from .nodes import Context

    ctx = Context(a.models_dir, threads=a.threads, source_override=a.source)
    result = run_graph(g, ctx, max_frames=a.max_frames)
    records = result["records"]

    sers = [n for n in g.nodes if n.type == "serialize"]
    if a.formats:
        fmts = {f.strip() for f in a.formats.split(",") if f.strip()}
    else:
        fmts = {n.params.get("format", "json") for n in sers} or {"json"}
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(a.workflow).stem
    for fmt in sorted(fmts):
        template = next(
            (n.params.get("template") for n in sers
             if n.params.get("format") == fmt and n.params.get("template")),
            None)
        text = exp.export(records, fmt, template)
        path = out_dir / f"{stem}.{fmt}"
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path}  ({len(records)} records)")
    print(f"frames={result['frames']} elapsed={result['elapsed_s']}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
