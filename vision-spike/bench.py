#!/usr/bin/env python3
"""
CPU benchmark spike: detect -> crop -> classify, on weak hardware.

Measures per-stage latency (p50/p95), end-to-end FPS and peak RAM, for
YOLOX-nano / YOLOX-tiny (Apache-2.0) + a MobileNet-class classifier,
at 1, 2 and 4 ONNX Runtime threads.

Honesty notes (printed in the report too):
  * Timings are real measurements on THIS machine.
  * If the classifier could not be downloaded, a generated MobileNet-style
    network with RANDOM weights is used. That is valid for latency/RAM,
    NOT for accuracy.
  * Detection counts only mean something with real footage (--source).
"""
import argparse, json, os, platform, sys, time, urllib.request
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import psutil

HERE = Path(__file__).resolve().parent
MODELS = HERE / "models"
MODELS.mkdir(exist_ok=True)

YOLOX_BASE = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/"
DETECTORS = {"yolox_nano": YOLOX_BASE + "yolox_nano.onnx",
             "yolox_tiny": YOLOX_BASE + "yolox_tiny.onnx"}
CLASSIFIER_URLS = [
    "https://github.com/onnx/models/raw/main/validated/vision/classification/mobilenet/model/mobilenetv2-12.onnx",
    "https://github.com/opencv/opencv_zoo/raw/main/models/image_classification_mobilenet/image_classification_mobilenetv2_2022apr.onnx",
]
PERSON = 0  # COCO class index


def download(url, dest):
    if dest.exists() and dest.stat().st_size > 100_000:
        return True
    try:
        print(f"  downloading {url.split('/')[-1]} ...", flush=True)
        req = urllib.request.Request(url, headers={"User-Agent": "vision-spike"})
        with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        if dest.stat().st_size < 100_000:  # LFS pointer / error page
            dest.unlink()
            return False
        return True
    except Exception as e:
        print(f"  failed: {e}")
        dest.unlink(missing_ok=True)
        return False


def build_synthetic_classifier(path):
    """MobileNetV1-shaped network (same FLOPs class), random weights."""
    import onnx
    from onnx import helper, TensorProto, numpy_helper
    rng = np.random.default_rng(0)
    nodes, inits = [], []

    def w(name, shape):
        fan = int(np.prod(shape[1:]))
        inits.append(numpy_helper.from_array(
            (rng.standard_normal(shape) * np.sqrt(2.0 / fan)).astype(np.float32), name))

    def conv(x, cin, cout, k, s, group, i):
        w(f"w{i}", (cout, cin // group, k, k))
        inits.append(numpy_helper.from_array(np.zeros(cout, np.float32), f"b{i}"))
        nodes.append(helper.make_node("Conv", [x, f"w{i}", f"b{i}"], [f"c{i}"], kernel_shape=[k, k],
                                      strides=[s, s], pads=[k // 2] * 4, group=group))
        nodes.append(helper.make_node("Relu", [f"c{i}"], [f"r{i}"]))
        return f"r{i}"

    cfg = [(32, 64, 1), (64, 128, 2), (128, 128, 1), (128, 256, 2), (256, 256, 1), (256, 512, 2)] + \
          [(512, 512, 1)] * 5 + [(512, 1024, 2), (1024, 1024, 1)]
    x, i = conv("input", 3, 32, 3, 2, 1, 0), 1
    for cin, cout, s in cfg:
        x = conv(x, cin, cin, 3, s, cin, i); i += 1
        x = conv(x, cin, cout, 1, 1, 1, i); i += 1
    nodes.append(helper.make_node("GlobalAveragePool", [x], ["gap"]))
    nodes.append(helper.make_node("Flatten", ["gap"], ["flat"], axis=1))
    w("fcw", (1000, 1024))
    inits.append(numpy_helper.from_array(np.zeros(1000, np.float32), "fcb"))
    nodes.append(helper.make_node("Gemm", ["flat", "fcw", "fcb"], ["logits"], transB=1))
    g = helper.make_graph(
        nodes, "synthetic_mobilenet",
        [helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 3, 224, 224])],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [1, 1000])], inits)
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 13)])
    m.ir_version = 8
    onnx.save(m, str(path))


def get_classifier():
    for url in CLASSIFIER_URLS:
        dest = MODELS / url.split("/")[-1]
        if download(url, dest):
            return dest, False
    dest = MODELS / "synthetic_mobilenet.onnx"
    print("  classifier download failed -> generating synthetic MobileNet (RANDOM weights, latency only)")
    if not dest.exists():
        build_synthetic_classifier(dest)
    return dest, True


def session(path, threads):
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])


# ---- YOLOX pre/post ------------------------------------------------------
def letterbox(img, size):
    h, w = img.shape[:2]
    r = min(size / h, size / w)
    nh, nw = int(h * r), int(w * r)
    out = np.full((size, size, 3), 114, np.uint8)
    out[:nh, :nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    return out, r


_grid_cache = {}
def grids(size):
    if size in _grid_cache:
        return _grid_cache[size]
    gs, ss = [], []
    for s in (8, 16, 32):
        n = size // s
        xv, yv = np.meshgrid(np.arange(n), np.arange(n))
        gs.append(np.stack((xv, yv), 2).reshape(-1, 2)); ss.append(np.full((n * n, 1), s))
    _grid_cache[size] = (np.concatenate(gs).astype(np.float32), np.concatenate(ss).astype(np.float32))
    return _grid_cache[size]


def detect(sess, frame, size=416, conf=0.35, nms=0.45):
    img, r = letterbox(frame, size)
    blob = np.ascontiguousarray(img.transpose(2, 0, 1)[None].astype(np.float32))
    out = sess.run(None, {sess.get_inputs()[0].name: blob})[0][0]
    g, s = grids(size)
    xy = (out[:, :2] + g) * s
    wh = np.exp(out[:, 2:4]) * s
    scores = out[:, 4:5] * out[:, 5:]
    cls = scores.argmax(1)
    sc = scores[np.arange(len(cls)), cls]
    keep = (sc > conf) & (cls == PERSON)
    if not keep.any():
        return []
    xy, wh, sc = xy[keep], wh[keep], sc[keep]
    boxes = np.concatenate([xy - wh / 2, wh], 1) / r
    idx = cv2.dnn.NMSBoxes(boxes.tolist(), sc.tolist(), conf, nms)
    return [boxes[i].astype(int).tolist() + [float(sc[i])] for i in np.array(idx).reshape(-1)]


def classify(sess, frame, box):
    x, y, w, h, _ = box
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    crop = cv2.resize(frame[y0:y1, x0:x1], (224, 224))[:, :, ::-1].astype(np.float32) / 255.0
    crop = (crop - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    blob = np.ascontiguousarray(crop.transpose(2, 0, 1)[None].astype(np.float32))
    return int(sess.run(None, {sess.get_inputs()[0].name: blob})[0].argmax())


# ---- frames ----------------------------------------------------------------
def frames(source, n):
    if source == "synthetic":
        rng = np.random.default_rng(1)
        base = rng.integers(0, 255, (480, 640, 3), dtype=np.uint8)
        for i in range(n):
            yield np.roll(base, i * 3, axis=1)
        return
    cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
    if not cap.isOpened():
        sys.exit(f"Cannot open source: {source}")
    got = 0
    while got < n:
        ok, f = cap.read()
        if not ok:
            if source.isdigit():
                break
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0); continue
        got += 1
        yield f
    cap.release()


def pct(a, p):
    return float(np.percentile(a, p)) if len(a) else 0.0


def run_case(det_path, cls_path, threads, source, n, warm=8):
    proc = psutil.Process()
    dsess, csess = session(det_path, threads), session(cls_path, threads)
    td, tc, tt, ndet = [], [], [], 0
    peak = proc.memory_info().rss
    for i, f in enumerate(frames(source, n + warm)):
        t0 = time.perf_counter()
        boxes = detect(dsess, f)
        t1 = time.perf_counter()
        for b in boxes[:4]:  # cap crops per frame like a real node would
            classify(csess, f, b)
        t2 = time.perf_counter()
        peak = max(peak, proc.memory_info().rss)
        if i >= warm:
            td.append((t1 - t0) * 1e3); tc.append((t2 - t1) * 1e3)
            tt.append((t2 - t0) * 1e3); ndet += len(boxes)
    return {
        "detector": det_path.stem, "threads": threads, "frames": len(tt),
        "detect_ms_p50": round(pct(td, 50), 1), "detect_ms_p95": round(pct(td, 95), 1),
        "classify_ms_total_p50": round(pct(tc, 50), 1),
        "e2e_ms_p50": round(pct(tt, 50), 1), "e2e_ms_p95": round(pct(tt, 95), 1),
        "fps_sustained": round(1000 / max(np.mean(tt), 1e-6), 2),
        "persons_detected_total": ndet, "peak_rss_mb": round(peak / 2**20),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="synthetic",
                    help="'synthetic' | webcam index like 0 | path to video file")
    ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--threads", default="1,2,4")
    a = ap.parse_args()

    print("== system ==")
    vm = psutil.virtual_memory()
    info = {
        "cpu": platform.processor() or platform.machine(),
        "logical_cores": psutil.cpu_count(), "physical_cores": psutil.cpu_count(logical=False),
        "ram_total_gb": round(vm.total / 2**30, 1), "ram_free_gb": round(vm.available / 2**30, 1),
        "python": platform.python_version(), "onnxruntime": ort.__version__, "os": platform.platform(),
        "source": a.source,
    }
    print(json.dumps(info, indent=2))

    print("== models ==")
    dets = []
    for name, url in DETECTORS.items():
        p = MODELS / f"{name}.onnx"
        if download(url, p):
            dets.append(p)
    if not dets:
        sys.exit("Could not download any detector. Check your internet connection.")
    cls_path, synthetic = get_classifier()
    info["classifier"] = cls_path.name
    info["classifier_is_synthetic_random_weights"] = synthetic

    print("== benchmark (this takes a few minutes; keep the laptop plugged in) ==")
    results = []
    for d in dets:
        for t in [int(x) for x in a.threads.split(",")]:
            print(f"  {d.stem} / {t} thread(s) ...", flush=True)
            results.append(run_case(d, cls_path, t, a.source, a.frames))

    hdr = f"{'detector':<12}{'thr':>4}{'det p50':>9}{'det p95':>9}{'cls ms':>8}{'e2e p50':>9}{'fps':>7}{'RAM MB':>8}"
    print("\n" + hdr + "\n" + "-" * len(hdr))
    for r in results:
        print(f"{r['detector']:<12}{r['threads']:>4}{r['detect_ms_p50']:>9}{r['detect_ms_p95']:>9}"
              f"{r['classify_ms_total_p50']:>8}{r['e2e_ms_p50']:>9}{r['fps_sustained']:>7}{r['peak_rss_mb']:>8}")
    if synthetic:
        print("\nNOTE: classifier = random weights (latency only).")
    if a.source == "synthetic":
        print("NOTE: synthetic frames contain no people, so classify time is ~0. "
              "Re-run with --source 0 (webcam) or a video file for the real pipeline.")

    out = HERE / "spike_results.json"
    out.write_text(json.dumps({"system": info, "results": results}, indent=2))
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
