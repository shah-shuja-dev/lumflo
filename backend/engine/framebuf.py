"""Latest-frame, drop-oldest buffer shared by the worker and the prove script.

Single slot: a producer that outpaces the consumer overwrites the pending frame
and counts it as dropped, so the queue can never grow and the consumer always
sees the freshest frame (plan.md section 4.2). Django-free: threading only.

ponytail: single slot (bound = 1) is exactly the "latest frame only" the plan
specifies for RTSP; widen to collections.deque(maxlen=N) if a node ever needs a
short look-back window.
"""
from __future__ import annotations

import threading


class LatestFrameBuffer:
    def __init__(self):
        self._cond = threading.Condition()
        self._frame = None
        self._has = False
        self._closed = False
        self.dropped = 0

    def put(self, frame) -> None:
        with self._cond:
            if self._has:                 # pending frame never consumed
                self.dropped += 1
            self._frame = frame
            self._has = True
            self._cond.notify()

    def get(self, timeout: float | None = 1.0):
        """Block for the freshest frame; return None on timeout or when closed
        and empty."""
        with self._cond:
            if not self._has and not self._closed:
                self._cond.wait(timeout)
            if self._has:
                self._has = False
                return self._frame
            return None

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    @property
    def closed(self) -> bool:
        return self._closed

    def __iter__(self):
        """Drain frames until closed and empty; usable as executor `frames=`."""
        while True:
            with self._cond:
                while not self._has and not self._closed:
                    self._cond.wait(1.0)
                if self._has:
                    self._has = False
                    frame = self._frame
                else:
                    return
            yield frame
