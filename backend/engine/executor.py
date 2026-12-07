"""Topological per-frame graph executor.

Validates, compiles a topological order, then for each sampled frame runs the
nodes in order passing typed values along edges, collecting the rows that each
serialize node produces. See plan.md section 4.3.

Headless by default (the CLI path). The API worker (Phase 2) drives the same
run() with optional hooks, all keyword-only so the CLI signature is unchanged:

  frames       an iterable of Frame to consume instead of the source node's
               own iterator (webcam push / drop-oldest live buffer).
  emit         callback(event_type, payload) for frame/overlay/stats/record.
  should_stop  callback() -> bool, checked once per frame to end a live run.
  record_sink  callback(row) per record; when given, records are streamed out
               and NOT kept in memory, so a long run stays under the ceiling.
"""
from __future__ import annotations

import time
from collections import deque

from .graph import CATALOGUE, Graph, topo_order, validate
from .nodes import NODE_RUNNERS, Context, iter_source


def run(graph: Graph, ctx: Context, max_frames: int | None = None, *,
        frames=None, emit=None, should_stop=None, record_sink=None) -> dict:
    """Run the workflow over its source; return {records, frames, elapsed_s}.

    Each row carries the originating frame_id. Assumes a single source node;
    the first source in topological order is driven when `frames` is not given.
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
    frames_done = 0
    recent = deque(maxlen=30)          # frame finish times, for rolling fps
    t0 = time.perf_counter()
    frame_iter = frames if frames is not None else iter_source(src, ctx)

    for frame in frame_iter:
        if should_stop and should_stop():
            break
        outputs: dict[str, dict] = {src.id: {"frame": frame}}
        node_ms: dict[str, float] = {}
        fe0 = time.perf_counter()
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
            n0 = time.perf_counter()
            out = NODE_RUNNERS[node.type](node, inputs, ctx)
            node_ms[nid] = round((time.perf_counter() - n0) * 1000, 1)
            outputs[nid] = out
            if node.type == "serialize":
                for r in out["records"]:
                    row = dict(r)
                    row["frame_id"] = frame.frame_id
                    if record_sink:
                        record_sink(row)
                    else:
                        records.append(row)
                    if emit:
                        emit("record", row)
        frames_done += 1

        if emit:
            now = time.perf_counter()
            recent.append(now)
            fps = ((len(recent) - 1) / (recent[-1] - recent[0])
                   if len(recent) > 1 else 0.0)
            dets = next((o["detections"] for o in outputs.values()
                         if "detections" in o), [])
            labels = next((o["labels"] for o in outputs.values()
                           if "labels" in o), [])
            emit("frame", {"frame_id": frame.frame_id, "image": frame.image})
            emit("overlay", {"frame_id": frame.frame_id,
                             "detections": dets, "labels": labels})
            emit("stats", {"frame_id": frame.frame_id, "nodes": node_ms,
                           "e2e_ms": round((now - fe0) * 1000, 1),
                           "fps": round(fps, 2)})

        if max_frames and frames_done >= max_frames:
            break

    return {"records": records, "frames": frames_done,
            "elapsed_s": round(time.perf_counter() - t0, 3)}
