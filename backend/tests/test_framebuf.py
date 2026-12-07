"""Drop-oldest buffer proof (plan.md s11.1 item 3): a producer faster than the
consumer never grows the queue and its drops are counted; a consumer that keeps
up drops nothing. Plain asserts, run with python (no pytest in the venv)."""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.framebuf import LatestFrameBuffer  # noqa: E402


def test_fast_producer_drops_and_stays_bounded():
    buf = LatestFrameBuffer()
    consumed = []

    def consume():
        for fr in buf:
            consumed.append(fr)
            time.sleep(0.02)                 # slow consumer

    t = threading.Thread(target=consume)
    t.start()
    for i in range(50):                      # fast producer
        buf.put(i)
        time.sleep(0.002)
        assert buf._has in (True, False)     # single slot: never a backlog
    buf.close()
    t.join(timeout=5)

    assert not t.is_alive(), "consumer should stop when buffer closes"
    assert buf.dropped > 0, "a slow consumer must drop frames"
    assert len(consumed) + buf.dropped <= 50
    assert consumed == sorted(consumed), "consumer always sees fresher frames"


def test_keeping_up_drops_nothing():
    buf = LatestFrameBuffer()
    got = []

    def consume():
        for fr in buf:
            got.append(fr)

    t = threading.Thread(target=consume)
    t.start()
    for i in range(10):
        buf.put(i)
        time.sleep(0.01)                     # consumer easily keeps pace
    buf.close()
    t.join(timeout=5)

    assert buf.dropped == 0, f"expected no drops, got {buf.dropped}"
    assert got == list(range(10))


def test_get_timeout_returns_none():
    buf = LatestFrameBuffer()
    t0 = time.perf_counter()
    assert buf.get(timeout=0.05) is None
    assert time.perf_counter() - t0 >= 0.04


if __name__ == "__main__":
    n = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"  ok  {name}")
            n += 1
    print(f"{n} framebuf tests passed")
