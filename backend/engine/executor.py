"""Topological per-frame graph executor.

Validates, compiles a topological order, then for each sampled frame runs the
nodes in order passing typed values along edges, collecting the rows that each
serialize node produces. Headless; the API layer (Phase 2) adds event emission.
See plan.md section 4.3.
"""
from __future__ import annotations

import time

from .graph import CATALOGUE, Graph, topo_order, validate
from .nodes import NODE_RUNNERS, Context, iter_source


def run(graph: Graph, ctx: Context, max_frames: int | None = None) -> dict:
    """Run the workflow over its source; return {records, frames, elapsed_s}.

    Each row carries the originating frame_id. Assumes a single source node
    (the CLI case); the first source in topological order is driven.
    """
    validate(graph)
    order = topo_order(graph)
    by_id = {n.id: n for n in graph.nodes}
    sources = [n for n in graph.nodes if CATALOGUE[n.type].is_source]
    src = sources[0]

    wiring: dict[tuple[str, str], tuple[str, str]] = {}
    for e in graph.edges:
        wiring[(e.dst_node, e.dst_port)] = (e.src_node, e.src_port)

    records: list[dict] = []
    frames = 0
    t0 = time.perf_counter()
    for frame in iter_source(src, ctx):
        outputs: dict[str, dict] = {src.id: {"frame": frame}}
        for nid in order:
            if nid == src.id:
                continue
            node = by_id[nid]
            spec = CATALOGUE[node.type]
            inputs = {}
            for port in spec.inputs:
                wired = wiring.get((nid, port))
                if wired:
                    sn, sp = wired
                    inputs[port] = outputs[sn][sp]
            out = NODE_RUNNERS[node.type](node, inputs, ctx)
            outputs[nid] = out
            if node.type == "serialize":
                for r in out["records"]:
                    row = dict(r)
                    row.setdefault("frame_id", frame.frame_id)
                    records.append(row)
        frames += 1
        if max_frames and frames >= max_frames:
            break

    return {"records": records, "frames": frames,
            "elapsed_s": round(time.perf_counter() - t0, 3)}
