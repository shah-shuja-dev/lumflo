"""ONNX Runtime backend, YOLOX decoder and classifier pre/post.

The detector letterbox/grid/decode and the ORT session options are lifted from
the verified vision-spike/bench.py (plan.md section 13), generalised so the
kept classes come from the model manifest instead of a hardcoded index.

Imports onnxruntime, cv2 and numpy, so only the detect/classify node paths pull
this in; graph.py, validate, expr and export stay dependency-light.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort


# ---- manifest (plan.md section 6.1) ---------------------------------------
@dataclass
class ModelManifest:
    id: str
    task: str                       # "detection" | "classification"
    input: dict                     # size, mean, std, layout, color
    labels: list[str]
    output: dict                    # {"type": "softmax"} | {"decoder": "yolox"}
    runtime: str = "onnx"
    license: str = ""
    source: str = ""
    weights: str = ""               # .onnx filename relative to manifest dir
    dir: Path = field(default=None)

    @classmethod
    def load(cls, path: str | Path) -> "ModelManifest":
        p = Path(path)
        d = json.loads(p.read_text(encoding="utf-8"))
        labels = d.get("labels")
        if labels is None:
            lf = p.parent / "labels.txt"
            raw = lf.read_text(encoding="utf-8").splitlines() if lf.exists() else []
            labels = [x for x in raw if x.strip()]
        return cls(
            id=d["id"], task=d["task"], input=d.get("input", {}),
            labels=labels, output=d.get("output", {}),
            runtime=d.get("runtime", "onnx"), license=d.get("license", ""),
            source=d.get("source", ""), weights=d.get("weights", f"{d['id']}.onnx"),
            dir=p.parent)

    @property
    def weights_path(self) -> Path:
        return self.dir / self.weights


# ---- session (verbatim options from bench.py, threads default 1) ----------
def make_session(path: str | Path, threads: int = 1) -> ort.InferenceSession:
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])


class OnnxModel:
    """A loaded model: its manifest plus an ORT session."""

    def __init__(self, manifest: ModelManifest, threads: int = 1):
        self.manifest = manifest
        self.session = make_session(manifest.weights_path, threads)
        self.input_name = self.session.get_inputs()[0].name

    def infer(self, blob: np.ndarray) -> list[np.ndarray]:
        return self.session.run(None, {self.input_name: blob})


# ---- YOLOX detector (lifted from bench.py) --------------------------------
def letterbox(img, size):
    h, w = img.shape[:2]
    r = min(size / h, size / w)
    nh, nw = int(h * r), int(w * r)
    out = np.full((size, size, 3), 114, np.uint8)
    out[:nh, :nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    return out, r


_grid_cache: dict[int, tuple] = {}


def _grids(size):
    if size in _grid_cache:
        return _grid_cache[size]
    gs, ss = [], []
    for s in (8, 16, 32):
        n = size // s
        xv, yv = np.meshgrid(np.arange(n), np.arange(n))
        gs.append(np.stack((xv, yv), 2).reshape(-1, 2))
        ss.append(np.full((n * n, 1), s))
    _grid_cache[size] = (np.concatenate(gs).astype(np.float32),
                         np.concatenate(ss).astype(np.float32))
    return _grid_cache[size]


def run_detector(model: OnnxModel, frame, conf=0.35, nms=0.45, classes=None):
    """Return detections [{box:[x1,y1,x2,y2], score, class_id, class_name}].

    box is absolute pixels in the frame. `classes` (names) filters the output;
    empty/None keeps every class the model emits.
    """
    size = int((model.manifest.input.get("size") or [416])[0])
    names = model.manifest.labels
    img, r = letterbox(frame, size)
    blob = np.ascontiguousarray(img.transpose(2, 0, 1)[None].astype(np.float32))
    out = model.infer(blob)[0][0]
    g, s = _grids(size)
    xy = (out[:, :2] + g) * s
    wh = np.exp(out[:, 2:4]) * s
    scores = out[:, 4:5] * out[:, 5:]
    cls = scores.argmax(1)
    sc = scores[np.arange(len(cls)), cls]
    keep = sc > conf
    if classes:
        wanted = {i for i, n in enumerate(names) if n in set(classes)}
        keep &= np.isin(cls, list(wanted)) if wanted else np.zeros_like(keep)
    if not keep.any():
        return []
    xy, wh, sc, cls = xy[keep], wh[keep], sc[keep], cls[keep]
    boxes_xywh = np.concatenate([xy - wh / 2, wh], 1) / r
    idx = cv2.dnn.NMSBoxes(boxes_xywh.tolist(), sc.tolist(), conf, nms)
    dets = []
    for i in np.array(idx).reshape(-1):
        x, y, w, h = boxes_xywh[i]
        cid = int(cls[i])
        dets.append({
            "box": [int(x), int(y), int(x + w), int(y + h)],
            "score": round(float(sc[i]), 4),
            "class_id": cid,
            "class_name": names[cid] if cid < len(names) else str(cid),
        })
    return dets


# ---- classifier (lifted from bench.py preprocessing) ----------------------
def _softmax(x):
    e = np.exp(x - x.max())
    return e / e.sum()


def run_classifier(model: OnnxModel, crop, topk=1, min_score=0.0):
    """Return [{label, score}] top-k for one crop (BGR image)."""
    inp = model.manifest.input
    size = tuple(inp.get("size", [224, 224]))
    img = cv2.resize(crop, size)
    if inp.get("color", "RGB").upper() == "RGB":
        img = img[:, :, ::-1]
    x = img.astype(np.float32) / 255.0
    mean = inp.get("mean", [0.485, 0.456, 0.406])
    std = inp.get("std", [0.229, 0.224, 0.225])
    x = (x - mean) / std
    blob = np.ascontiguousarray(x.transpose(2, 0, 1)[None].astype(np.float32))
    logits = np.asarray(model.infer(blob)[0]).reshape(-1)
    probs = _softmax(logits)
    order = probs.argsort()[::-1][:max(1, topk)]
    names = model.manifest.labels
    out = []
    for i in order:
        score = round(float(probs[i]), 4)
        if score < min_score:
            continue
        out.append({"label": names[i] if i < len(names) else str(int(i)),
                    "score": score})
    return out
