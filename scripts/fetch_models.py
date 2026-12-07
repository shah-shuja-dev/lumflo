#!/usr/bin/env python3
"""Populate models/ for the engine.

Copies the ONNX weights the spike already downloaded into each model's
directory (weights are gitignored, never committed) and fetches the 1000
ImageNet class names for the classifier. If a weight is missing, run
vision-spike/bench.py first. Run: python scripts/fetch_models.py
"""
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPIKE = ROOT / "vision-spike" / "models"
MODELS = ROOT / "models"

# spike filename -> path under models/
COPIES = {
    "yolox_nano.onnx": "yolox-nano/yolox-nano.onnx",
    "mobilenetv2-12.onnx": "mobilenet-imagenet/mobilenet-imagenet.onnx",
}
LABELS_URLS = [
    "https://raw.githubusercontent.com/pytorch/hub/master/imagenet_classes.txt",
]


def main() -> int:
    missing = False
    for src, dst in COPIES.items():
        s, d = SPIKE / src, MODELS / dst
        d.parent.mkdir(parents=True, exist_ok=True)
        if d.exists() and d.stat().st_size > 100_000:
            print("have    ", dst)
        elif s.exists():
            shutil.copy2(s, d)
            print("copied  ", dst)
        else:
            print("MISSING ", s, "- run vision-spike/bench.py to download it")
            missing = True

    lp = MODELS / "mobilenet-imagenet" / "labels.txt"
    if not lp.exists():
        for url in LABELS_URLS:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "lumflo"})
                raw = urllib.request.urlopen(req, timeout=60).read().decode("utf-8")
                names = [ln.strip() for ln in raw.splitlines() if ln.strip()]
                if len(names) >= 1000:
                    lp.write_text("\n".join(names), encoding="utf-8")
                    print(f"wrote {len(names)} imagenet labels")
                    break
            except Exception as e:  # noqa: BLE001
                print("labels fetch failed:", e)
        else:
            print("no labels.txt (engine will emit numeric labels)")
    else:
        print("have     mobilenet-imagenet/labels.txt")

    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
