"""Worker + websocket verification (plan s4.1-4.3, s7).

- WorkerE2E: execute_run drives detect->serialize over a real clip, streams
  records to JSONL, and marks the run done. Also proves cooperative stop.
- RunEventsWsTest: an event broadcast to a run's group reaches a connected
  websocket client (in-memory channel layer, no Redis needed).

Run: manage.py test api.test_worker   (needs models/ weights + the fixture clip)
"""
import tempfile
from pathlib import Path

from asgiref.sync import sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.test import TestCase, override_settings

from lumflo.asgi import application

from .models import Run, Workflow
from .runner import execute_run, group_name

FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "vtest.avi"

GRAPH = {
    "schema": 1, "name": "people",
    "nodes": [
        {"id": "src", "type": "source.file", "params": {"path": "x"}},
        {"id": "det", "type": "detect",
         "params": {"model": "yolox-nano", "classes": ["person"], "conf": 0.35}},
        {"id": "ser", "type": "serialize", "params": {"format": "json"}},
    ],
    "edges": [
        {"from": ["src", "frame"], "to": ["det", "frame"]},
        {"from": ["det", "detections"], "to": ["ser", "detections"]},
    ],
}


class WorkerE2E(TestCase):
    def setUp(self):
        self.wf = Workflow.objects.create(name="wf", graph=GRAPH)

    def test_file_run_streams_records_and_finishes(self):
        if not FIXTURE.exists():
            self.skipTest(f"fixture missing: {FIXTURE}")
        with tempfile.TemporaryDirectory() as d, override_settings(RUNS_DIR=d):
            run = Run.objects.create(
                workflow=self.wf, source_kind="file",
                source_ref=str(FIXTURE), params={"max_frames": 3})
            r = execute_run(run.pk)
            self.assertEqual(r.status, Run.DONE, r.error)
            self.assertEqual(r.frames, 3)
            self.assertGreater(r.records_count, 0)
            self.assertTrue(r.jsonl_path.exists())
            lines = r.jsonl_path.read_text().strip().splitlines()
            self.assertEqual(len(lines), r.records_count)

    def test_stop_before_start_yields_stopped(self):
        if not FIXTURE.exists():
            self.skipTest(f"fixture missing: {FIXTURE}")
        with tempfile.TemporaryDirectory() as d, override_settings(RUNS_DIR=d):
            run = Run.objects.create(
                workflow=self.wf, source_kind="file",
                source_ref=str(FIXTURE), status=Run.STOPPING)
            r = execute_run(run.pk)
            self.assertEqual(r.status, Run.STOPPED)
            self.assertEqual(r.frames, 0)


class RunEventsWsTest(TestCase):
    async def test_group_event_reaches_client(self):
        wf = await sync_to_async(Workflow.objects.create)(name="w", graph=GRAPH)
        run = await sync_to_async(Run.objects.create)(workflow=wf)
        comm = WebsocketCommunicator(application, f"/ws/runs/{run.pk}/")
        connected, _ = await comm.connect()
        self.assertTrue(connected)
        layer = get_channel_layer()
        await layer.group_send(group_name(run.pk), {
            "type": "run.event", "event": "stats", "data": {"fps": 5}})
        msg = await comm.receive_json_from(timeout=2)
        self.assertEqual(msg["event"], "stats")
        self.assertEqual(msg["data"]["fps"], 5)
        await comm.disconnect()
