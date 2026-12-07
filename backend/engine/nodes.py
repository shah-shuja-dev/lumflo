"""Source iterators, per-frame node implementations and the runner registry.

Imports inference (onnxruntime, cv2) because detect/classify live here, so
importing this module needs the inference stack. graph/validate/expr/export do
not import it, and stay light. See plan.md section 5.2.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .expr import compile_expr, evaluate
from .graph import GNode
from .inference import ModelManifest, OnnxModel, run_classifier, run_detector


@dataclass
class Frame:
    image: np.ndarray       # BGR, as OpenCV reads it
    frame_id: int
    ts: float               # seconds from source start


class Context:
    """Run-time context: resolves and caches models, holds run settings."""

    def __init__(self, models_dir, threads: int = 1, source_override=None):
        self.models_dir = Path(models_dir)
        self.threads = threads
        self.source_override = source_override
        self._cache: dict[str, OnnxModel] = {}

    def load_model(self, model_id: str) -> OnnxModel:
        if model_id not in self._cache:
            mpath = self.models_dir / model_id / "manifest.json"
            if not mpath.exists():
                raise FileNotFoundError(
                    f"model {model_id!r}: no manifest at {mpath}")
            self._cache[model_id] = OnnxModel(
                ModelManifest.load(mpath), self.threads)
        return self._cache[model_id]


# ---- sources --------------------------------------------------------------
def iter_source(gnode: GNode, ctx: Context) -> Iterator[Frame]:
    p = gnode.params
    path = ctx.source_override or p.get("path")
    resize = p.get("resize")

    if gnode.type == "source.image":
        if not path:
            raise ValueError("source.image needs a path")
        img = cv2.imread(str(path))
        if img is None:
            raise ValueError(f"cannot read image: {path}")
        yield Frame(_maybe_resize(img, resize), 0, 0.0)
        return

    if gnode.type == "source.file":
        if not path:
            raise ValueError("source.file needs a path")
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            raise ValueError(f"cannot open video: {path}")
        native = cap.get(cv2.CAP_PROP_FPS) or 0
        want = p.get("fps")
        step = max(1, round(native / want)) if (want and native) else 1
        idx = out_id = 0
        while True:
            ok, f = cap.read()
            if not ok:
                break
            if idx % step == 0:
                ts = idx / native if native else float(out_id)
                yield Frame(_maybe_resize(f, resize), out_id, ts)
                out_id += 1
            idx += 1
        cap.release()
        return

    raise NotImplementedError(
        f"{gnode.type} source is not available in the CLI (Phase 2: API/webcam)")


def _maybe_resize(img, resize):
    if not resize:
        return img
    h, w = img.shape[:2]
    long = max(h, w)
    if long <= resize:
        return img
    scale = resize / long
    return cv2.resize(img, (int(w * scale), int(h * scale)))


# ---- per-frame nodes ------------------------------------------------------
def _detect(g: GNode, inputs: dict, ctx: Context) -> dict:
    frame: Frame = inputs["frame"]
    model = ctx.load_model(g.params["model"])
    dets = run_detector(
        model, frame.image,
        conf=g.params.get("conf", 0.35),
        nms=g.params.get("nms_iou", g.params.get("nms", 0.45)),
        classes=g.params.get("classes"))
    for i, d in enumerate(dets):
        d["id"] = i
    return {"detections": dets}


def _crop(g: GNode, inputs: dict, ctx: Context) -> dict:
    frame: Frame = inputs["frame"]
    dets = inputs["detections"]
    pad = int(g.params.get("padding", 0))
    min_size = int(g.params.get("min_size", 0))
    cap = int(g.params.get("max_crops", 4))
    h, w = frame.image.shape[:2]
    crops = []
    for d in dets[:cap]:
        x1, y1, x2, y2 = d["box"]
        x1, y1 = max(0, x1 - pad), max(0, y1 - pad)
        x2, y2 = min(w, x2 + pad), min(h, y2 + pad)
        if x2 - x1 < max(2, min_size) or y2 - y1 < max(2, min_size):
            continue
        crops.append({"det_id": d["id"], "box": [x1, y1, x2, y2],
                      "image": frame.image[y1:y2, x1:x2]})
    return {"crops": crops}


def _classify(g: GNode, inputs: dict, ctx: Context) -> dict:
    model = ctx.load_model(g.params["model"])
    topk = int(g.params.get("topk", 1))
    min_score = float(g.params.get("min_score", 0.0))
    labels = []
    for c in inputs["crops"]:
        res = run_classifier(model, c["image"], topk, min_score)
        if not res:
            continue
        labels.append({"target_id": c["det_id"], "label": res[0]["label"],
                       "score": res[0]["score"], "topk": res})
    return {"labels": labels}


def _filter(g: GNode, inputs: dict, ctx: Context) -> dict:
    node = compile_expr(g.params["condition"])
    kept = [it for it in inputs["in"] if evaluate(node, it)]
    return {"out": kept}


def _serialize(g: GNode, inputs: dict, ctx: Context) -> dict:
    dets = inputs.get("detections") or []
    labels = inputs.get("labels") or []
    fields = g.params.get("fields")
    by_target = {lab["target_id"]: lab for lab in labels}
    rows = []
    if dets:
        for d in dets:
            row = {"id": d["id"], "class_name": d["class_name"],
                   "score": d["score"], "box": d["box"]}
            lab = by_target.get(d["id"])
            if lab:
                row["label"] = lab["label"]
                row["label_score"] = lab["score"]
            rows.append(row)
    elif labels:
        rows = [{"target_id": lab["target_id"], "label": lab["label"],
                 "score": lab["score"]} for lab in labels]
    if fields:
        rows = [{k: r.get(k) for k in fields} for r in rows]
    return {"records": rows}


def _sink(g: GNode, inputs: dict, ctx: Context) -> dict:
    return {}


NODE_RUNNERS = {
    "detect": _detect,
    "crop": _crop,
    "classify": _classify,
    "filter": _filter,
    "serialize": _serialize,
    "preview": _sink,
    "results": _sink,
}
