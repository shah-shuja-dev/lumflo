#!/usr/bin/env python3
"""Download a small CC-licensed sample clip for the engine e2e test.

Default: OpenCV's vtest.avi (Apache-2.0 sample, people walking in a plaza),
which OpenCV's bundled FFmpeg decodes reliably across platforms. Pass --url to
use another clip (e.g. a traffic video for the vehicle-type workflow) and --out
to change the destination. Run: python scripts/fetch_sample_clip.py
"""
import argparse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "https://github.com/opencv/opencv/raw/4.x/samples/data/vtest.avi"
DEFAULT_OUT = ROOT / "backend" / "tests" / "fixtures" / "vtest.avi"


def fetch(url: str, out) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.stat().st_size > 100_000:
        print("have", out)
        return out
    print("downloading", url)
    req = urllib.request.Request(url, headers={"User-Agent": "lumflo"})
    with urllib.request.urlopen(req, timeout=120) as r, open(out, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    print(f"wrote {out} ({out.stat().st_size // 1024} KB)")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args()
    fetch(a.url, a.out)


if __name__ == "__main__":
    main()
