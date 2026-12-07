"""Record exporters: JSON, CSV, TXT.

No inference import, so test_export runs without onnxruntime. Output is
deterministic (sorted JSON keys, stable CSV column order, "\\n" line endings)
so golden-file tests are reproducible. See plan.md sections 5.2 and 11.1.
"""
from __future__ import annotations

import csv
import io
import json
import re

_TOKEN = re.compile(r"\{(\w+)\}")   # safe template: only {field_name}


def _cell(v):
    if isinstance(v, (list, dict)):
        return json.dumps(v, separators=(",", ":"), sort_keys=True)
    return "" if v is None else v


def to_json(records: list[dict]) -> str:
    return json.dumps(records, indent=2, sort_keys=True) + "\n"


def to_csv(records: list[dict]) -> str:
    if not records:
        return ""
    keys: list[str] = []
    for r in records:
        for k in r:
            if k not in keys:
                keys.append(k)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=keys, extrasaction="ignore",
                       lineterminator="\n")
    w.writeheader()
    for r in records:
        w.writerow({k: _cell(r.get(k)) for k in keys})
    return buf.getvalue()


def to_txt(records: list[dict], template: str | None = None) -> str:
    lines = []
    for r in records:
        if template:
            lines.append(_TOKEN.sub(lambda m: str(r.get(m.group(1), "")),
                                    template))
        else:
            lines.append(" ".join(f"{k}={_cell(r.get(k))}" for k in r))
    return "\n".join(lines) + ("\n" if lines else "")


def export(records: list[dict], fmt: str, template: str | None = None) -> str:
    fmt = (fmt or "json").lower()
    if fmt == "json":
        return to_json(records)
    if fmt == "csv":
        return to_csv(records)
    if fmt == "txt":
        return to_txt(records, template)
    raise ValueError(f"unknown export format {fmt!r} (json|csv|txt)")
