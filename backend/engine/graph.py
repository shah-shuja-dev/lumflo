"""Workflow graph model, node catalogue and validator.

Pure data + validation, no Django and no inference imports, so the CLI and
tests load it without the web stack or onnxruntime. See plan.md section 5.
"""
from __future__ import annotations

import graphlib
import json
from dataclasses import dataclass, field
from pathlib import Path

# ---- port types (plan.md section 5.1) -------------------------------------
FRAME = "frame"
DETECTIONS = "detections"
CROPS = "crops"
LABELS = "labels"
MASKS = "masks"
RECORDS = "records"

PORT_COLORS = {
    FRAME: "blue", DETECTIONS: "yellow", CROPS: "violet",
    LABELS: "green", MASKS: "pink", RECORDS: "white",
}

# filter is polymorphic: it passes a list payload through unchanged.
_LISTY = frozenset({DETECTIONS, LABELS})


@dataclass(frozen=True)
class NodeSpec:
    """Static description of a node type: its ports and required params."""
    type: str
    inputs: dict[str, str]          # port name -> port type
    outputs: dict[str, str]         # port name -> port type
    required_params: tuple[str, ...] = ()
    required_inputs: tuple[str, ...] = ()   # input ports that must be wired
    is_source: bool = False
    # ports whose payload type is resolved from the incoming edge (filter)
    passthrough: tuple[str, ...] = ()


# ---- node catalogue (plan.md section 5.2) ---------------------------------
CATALOGUE: dict[str, NodeSpec] = {
    "source.file":  NodeSpec("source.file",  {}, {"frame": FRAME}, is_source=True),
    "source.image": NodeSpec("source.image", {}, {"frame": FRAME}, is_source=True),
    "source.webcam": NodeSpec("source.webcam", {}, {"frame": FRAME}, is_source=True),
    "source.rtsp": NodeSpec("source.rtsp", {}, {"frame": FRAME},
                            required_params=("url",), is_source=True),
    "detect": NodeSpec(
        "detect", {"frame": FRAME}, {"detections": DETECTIONS},
        required_params=("model",), required_inputs=("frame",)),
    "crop": NodeSpec(
        "crop", {"frame": FRAME, "detections": DETECTIONS}, {"crops": CROPS},
        required_inputs=("frame", "detections")),
    "classify": NodeSpec(
        "classify", {"crops": CROPS}, {"labels": LABELS},
        required_params=("model",), required_inputs=("crops",)),
    "filter": NodeSpec(
        "filter", {"in": DETECTIONS}, {"out": DETECTIONS},
        required_params=("condition",), required_inputs=("in",),
        passthrough=("in", "out")),
    "serialize": NodeSpec(
        "serialize",
        {"labels": LABELS, "detections": DETECTIONS, "masks": MASKS},
        {"records": RECORDS}, required_params=("format",)),
    "preview": NodeSpec("preview", {"frame": FRAME}, {}),
    "results": NodeSpec("results", {"records": RECORDS}, {},
                        required_inputs=("records",)),
}


@dataclass(frozen=True)
class GNode:
    id: str
    type: str
    params: dict = field(default_factory=dict)
    pos: tuple[float, float] | None = None


@dataclass(frozen=True)
class GEdge:
    src_node: str
    src_port: str
    dst_node: str
    dst_port: str


@dataclass
class Graph:
    schema: int
    name: str
    nodes: list[GNode]
    edges: list[GEdge]

    @classmethod
    def from_dict(cls, d: dict) -> "Graph":
        if not isinstance(d, dict):
            raise GraphError("workflow must be a JSON object")
        nodes = [
            GNode(n.get("id"), n.get("type"), n.get("params", {}) or {},
                  tuple(n["pos"]) if n.get("pos") else None)
            for n in d.get("nodes", [])
        ]
        edges = []
        for e in d.get("edges", []):
            try:
                (sn, sp), (dn, dp) = e["from"], e["to"]
            except (KeyError, ValueError, TypeError):
                raise GraphError(f"malformed edge: {e!r}")
            edges.append(GEdge(sn, sp, dn, dp))
        return cls(d.get("schema"), d.get("name", ""), nodes, edges)

    @classmethod
    def load(cls, path: str | Path) -> "Graph":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def node(self, nid: str) -> GNode | None:
        return next((n for n in self.nodes if n.id == nid), None)


class GraphError(ValueError):
    """Raised when a workflow graph is invalid. Message is user-facing."""


def validate(g: Graph) -> Graph:
    """Raise GraphError on the first problem; return the graph if it is sound.

    Checks: schema version, unique node ids, known node types, edges reference
    real nodes/ports, port-type compatibility, at most one edge per input port,
    required inputs wired, required params present, exactly one source, no
    cycles. See plan.md section 4.3 step 1.
    """
    if g.schema != 1:
        raise GraphError(f"unsupported schema {g.schema!r}; expected 1")

    ids = [n.id for n in g.nodes]
    if not ids:
        raise GraphError("workflow has no nodes")
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise GraphError(f"duplicate node id(s): {', '.join(sorted(dupes))}")
    for n in g.nodes:
        if not n.id:
            raise GraphError("every node needs an id")
        if n.type not in CATALOGUE:
            raise GraphError(f"node {n.id!r}: unknown type {n.type!r}")

    specs = {n.id: CATALOGUE[n.type] for n in g.nodes}

    if not any(s.is_source for s in specs.values()):
        raise GraphError("workflow has no source node")

    # edges: endpoints and ports exist, one incoming edge per input port
    incoming: dict[tuple[str, str], GEdge] = {}
    for e in g.edges:
        if e.src_node not in specs:
            raise GraphError(f"edge from unknown node {e.src_node!r}")
        if e.dst_node not in specs:
            raise GraphError(f"edge to unknown node {e.dst_node!r}")
        src, dst = specs[e.src_node], specs[e.dst_node]
        if e.src_port not in src.outputs:
            raise GraphError(
                f"node {e.src_node!r} ({src.type}) has no output port "
                f"{e.src_port!r}")
        if e.dst_port not in dst.inputs:
            raise GraphError(
                f"node {e.dst_node!r} ({dst.type}) has no input port "
                f"{e.dst_port!r}")
        key = (e.dst_node, e.dst_port)
        if key in incoming:
            raise GraphError(
                f"input {e.dst_node}.{e.dst_port} wired more than once")
        incoming[key] = e

    # required params and required inputs
    for n in g.nodes:
        spec = specs[n.id]
        for p in spec.required_params:
            if p not in n.params or n.params[p] in (None, ""):
                raise GraphError(f"node {n.id!r} ({n.type}) missing param {p!r}")
        for port in spec.required_inputs:
            if (n.id, port) not in incoming:
                raise GraphError(
                    f"node {n.id!r} ({n.type}) needs input {port!r} connected")

    # serialize needs at least one of its optional inputs
    for n in g.nodes:
        if n.type == "serialize" and not any(
                (n.id, p) in incoming for p in CATALOGUE["serialize"].inputs):
            raise GraphError(
                f"node {n.id!r} (serialize) has no input connected")

    _assert_acyclic(g)
    _check_types(g, specs, incoming)
    return g


def _check_types(g: Graph, specs: dict, incoming: dict):
    """Type-check every edge. A passthrough node (filter) carries its input
    payload type through unchanged, so resolve its output type from the edge
    feeding its 'in' port, in topological order (chained filters resolve)."""
    out_type: dict[tuple[str, str], str] = {}
    for nid in topo_order(g):
        spec = specs[nid]
        for port, static_t in spec.outputs.items():
            if port in spec.passthrough:
                e = incoming.get((nid, "in"))
                out_type[(nid, port)] = (
                    out_type[(e.src_node, e.src_port)] if e else static_t)
            else:
                out_type[(nid, port)] = static_t
    for e in g.edges:
        stype = out_type[(e.src_node, e.src_port)]
        dst = specs[e.dst_node]
        if e.dst_port in dst.passthrough:
            if stype not in _LISTY:
                raise GraphError(
                    f"{dst.type}.{e.dst_port} accepts detections or labels, "
                    f"got {stype}")
        else:
            dtype = dst.inputs[e.dst_port]
            if stype != dtype:
                raise GraphError(
                    f"type mismatch: {e.src_node}.{e.src_port} ({stype}) -> "
                    f"{e.dst_node}.{e.dst_port} ({dtype})")


def _assert_acyclic(g: Graph):
    deps: dict[str, set[str]] = {n.id: set() for n in g.nodes}
    for e in g.edges:
        deps[e.dst_node].add(e.src_node)
    try:
        graphlib.TopologicalSorter(deps).prepare()
    except graphlib.CycleError as ex:
        cycle = " -> ".join(ex.args[1])
        raise GraphError(f"workflow has a cycle: {cycle}")


def topo_order(g: Graph) -> list[str]:
    """Node ids in execution order. Assumes validate() has passed."""
    deps: dict[str, set[str]] = {n.id: set() for n in g.nodes}
    for e in g.edges:
        deps[e.dst_node].add(e.src_node)
    return list(graphlib.TopologicalSorter(deps).static_order())
