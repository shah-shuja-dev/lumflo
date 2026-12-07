"""Execute one queued Run.

Drains the workflow's source into a drop-oldest buffer, runs the graph executor
over it, streams each record to the run's JSONL file, and broadcasts
frame/overlay/stats/record events to the run's channel group (plan s4.3). Stop
is cooperative via the run's DB status. Shared by the `run_worker` command and
the worker tests, so it never blocks on the web process.
"""
from __future__ import annotations

import base64
import json

import cv2
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.utils import timezone

from engine.executor import run as run_graph
from engine.framebuf import LatestFrameBuffer
from engine.graph import CATALOGUE, Graph
from engine.nodes import Context, ModelTooLarge
from engine.sources import start_pump

from .crypto import decrypt_url
from .models import Run


def group_name(run_id: int) -> str:
    return f"run_{run_id}"


def _rss_mb() -> float:
    try:
        import psutil
        return round(psutil.Process().memory_info().rss / 1e6, 1)
    except Exception:
        return 0.0


def _jpeg_b64(img) -> str:
    ok, enc = cv2.imencode(".jpg", img)
    return base64.b64encode(enc).decode() if ok else ""


def execute_run(run_id: int) -> Run:
    """Run to completion (or stop/error). Returns the final Run row."""
    run = Run.objects.get(pk=run_id)
    if run.status == Run.STOPPING:          # stopped before the worker got to it
        run.status = Run.STOPPED
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "finished_at"])
        return run
    run.status = Run.RUNNING
    run.started_at = timezone.now()
    run.error = ""
    run.save(update_fields=["status", "started_at", "error"])

    layer = get_channel_layer()
    grp = group_name(run_id)
    buf = LatestFrameBuffer()

    def emit(kind, data):
        if not layer:
            return
        if kind == "frame":
            data = {"frame_id": data["frame_id"], "jpeg": _jpeg_b64(data["image"])}
        elif kind == "stats":
            data = {**data, "dropped": buf.dropped, "rss_mb": _rss_mb()}
        async_to_sync(layer.group_send)(
            grp, {"type": "run.event", "event": kind, "data": data})

    def should_stop():
        return Run.objects.filter(pk=run_id, status=Run.STOPPING).exists()

    run.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    fh = run.jsonl_path.open("w", encoding="utf-8")

    def sink(row):
        nonlocal count
        fh.write(json.dumps(row, sort_keys=True) + "\n")
        count += 1

    try:
        g = Graph.from_dict(run.workflow.graph)
        ctx = Context(settings.MODELS_DIR, threads=settings.INFER_THREADS,
                      mem_ceiling_mb=settings.MEM_CEILING_MB)
        src = next(n for n in g.nodes if CATALOGUE[n.type].is_source)

        if run.source_kind == "webcam" or src.type == "source.webcam":
            _start_webcam_receiver(run_id, layer, buf)
            frames = buf
        else:
            ref = decrypt_url(run.source_ref) if run.source_ref else None
            ctx.source_override = ref
            start_pump(src, ctx, buf)
            frames = buf

        max_frames = run.params.get("max_frames")
        result = run_graph(g, ctx, max_frames=max_frames, frames=frames,
                           emit=emit, should_stop=should_stop, record_sink=sink)
        stopped = should_stop()
        run.frames = result["frames"]
        run.dropped = buf.dropped
        run.records_count = count
        run.status = Run.STOPPED if stopped else Run.DONE
    except ModelTooLarge as e:
        run.status = Run.ERROR
        run.error = str(e)
    except Exception as e:                       # noqa: BLE001 - surface to UI
        run.status = Run.ERROR
        run.error = f"{type(e).__name__}: {e}"
    finally:
        fh.close()
        buf.close()
        run.finished_at = timezone.now()
        run.save()

    emit("done", {"status": run.status, "frames": run.frames,
                  "dropped": run.dropped, "records": run.records_count,
                  "error": run.error})
    return run


def _start_webcam_receiver(run_id, layer, buf):
    """Drain base64 JPEG frames the websocket consumer pushes onto this run's
    private channel into the buffer. ponytail: daemon thread blocked on
    receive(); abandoned when the run ends (no clean shutdown needed for a
    single-user local run). Not e2e-verified without a browser (Phase 3)."""
    import threading

    import numpy as np

    from engine.nodes import Frame

    channel = async_to_sync(layer.new_channel)()
    run = Run.objects.get(pk=run_id)
    run.params = {**run.params, "frame_channel": channel}
    run.save(update_fields=["params"])

    def _recv():
        fid = 0
        while True:
            msg = async_to_sync(layer.receive)(channel)
            if msg.get("eof"):
                buf.close()
                return
            raw = base64.b64decode(msg["jpeg"])
            img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                buf.put(Frame(img, fid, 0.0))
                fid += 1

    threading.Thread(target=_recv, name="lumflo-webcam", daemon=True).start()
