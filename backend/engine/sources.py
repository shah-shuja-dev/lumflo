"""Feed a workflow source into a drop-oldest buffer from a producer thread.

File / image / rtsp are pulled by iter_source; this drains that iterator into a
LatestFrameBuffer so the executor (the consumer) always gets the freshest frame
and a slow pipeline drops the stale ones. Webcam has no pump: its frames are
pushed into the buffer by the websocket consumer instead.
"""
from __future__ import annotations

import threading

from .framebuf import LatestFrameBuffer
from .graph import GNode
from .nodes import Context, iter_source


def start_pump(gnode: GNode, ctx: Context,
               buf: LatestFrameBuffer) -> threading.Thread:
    """Start a daemon thread that reads the source into `buf` and closes it at
    EOF or on error. Returns the thread so the caller can join it."""
    def _run():
        try:
            for frame in iter_source(gnode, ctx):
                buf.put(frame)
        finally:
            buf.close()

    t = threading.Thread(target=_run, name="lumflo-pump", daemon=True)
    t.start()
    return t
