import tempfile

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

VALID = {
    "schema": 1, "name": "t",
    "nodes": [
        {"id": "src", "type": "source.file", "params": {"path": "x.mp4"}},
        {"id": "det", "type": "detect", "params": {"model": "yolox-nano"}},
        {"id": "ser", "type": "serialize", "params": {"format": "json"}},
    ],
    "edges": [
        {"from": ["src", "frame"], "to": ["det", "frame"]},
        {"from": ["det", "detections"], "to": ["ser", "detections"]},
    ],
}


class WorkflowApiTests(APITestCase):
    def test_create_list_export(self):
        r = self.client.post("/api/workflows/",
                             {"name": "wf", "graph": VALID}, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.content)
        wid = r.data["id"]
        r = self.client.get("/api/workflows/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 1)
        r = self.client.get(f"/api/workflows/{wid}/export/")
        self.assertEqual(r.data["name"], "t")

    def test_create_rejects_invalid_graph(self):
        bad = {**VALID, "edges": [
            {"from": ["det", "detections"], "to": ["ser", "detections"]}]}
        r = self.client.post("/api/workflows/",
                             {"name": "bad", "graph": bad}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, r.content)

    def test_validate_endpoint(self):
        r = self.client.post("/api/workflows/validate/",
                             {"graph": VALID}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["valid"])
        r = self.client.post("/api/workflows/validate/",
                             {"graph": {"schema": 1, "nodes": [], "edges": []}},
                             format="json")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(r.data["valid"])

    def test_models_list(self):
        r = self.client.get("/api/models/")
        self.assertEqual(r.status_code, 200)
        by_id = {m["id"]: m for m in r.data}
        self.assertIn("yolox-nano", by_id)
        self.assertEqual(by_id["yolox-nano"]["task"], "detection")
        self.assertEqual(by_id["yolox-nano"]["num_classes"], 80)


class RunApiTests(APITestCase):
    def setUp(self):
        r = self.client.post("/api/workflows/",
                             {"name": "wf", "graph": VALID}, format="json")
        self.wid = r.data["id"]

    def test_queue_run_on_file_source(self):
        r = self.client.post(f"/api/workflows/{self.wid}/runs/",
                             {"source_kind": "file", "source": "clip.mp4",
                              "params": {"max_frames": 5}}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data["status"], "queued")
        self.assertEqual(r.data["source_ref"], "clip.mp4")
        lst = self.client.get(f"/api/workflows/{self.wid}/runs/")
        self.assertEqual(len(lst.data), 1)

    def test_rtsp_source_is_masked_not_plaintext(self):
        url = "rtsp://admin:s3cret@10.0.0.9:554/stream"
        r = self.client.post(f"/api/workflows/{self.wid}/runs/",
                             {"source_kind": "rtsp", "source": url},
                             format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data["source_ref"], "rtsp://admin:***@10.0.0.9:554/stream")
        # stored value must be encrypted, never the plaintext password
        from .models import Run
        stored = Run.objects.get(pk=r.data["id"]).source_ref
        self.assertTrue(stored.startswith("enc:"))
        self.assertNotIn("s3cret", stored)

    def test_stop_sets_stopping(self):
        rid = self.client.post(f"/api/workflows/{self.wid}/runs/",
                              {"source_kind": "file", "source": "c.mp4"},
                              format="json").data["id"]
        r = self.client.post(f"/api/runs/{rid}/stop/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status"], "stopping")

    def test_results_export_formats(self):
        from .models import Run
        rid = self.client.post(f"/api/workflows/{self.wid}/runs/",
                              {"source_kind": "file", "source": "c.mp4"},
                              format="json").data["id"]
        with tempfile.TemporaryDirectory() as d:
            with override_settings(RUNS_DIR=d):
                run = Run.objects.get(pk=rid)
                run.jsonl_path.write_text(
                    '{"id":0,"class_name":"person","score":0.9,"frame_id":0}\n',
                    encoding="utf-8")
                j = self.client.get(f"/api/runs/{rid}/results/?format=json")
                self.assertEqual(j.status_code, 200)
                self.assertIn(b"person", j.content)
                c = self.client.get(f"/api/runs/{rid}/results/?format=csv")
                self.assertIn(b"class_name", c.content)
                self.assertEqual(c["Content-Type"], "text/csv")
                bad = self.client.get(f"/api/runs/{rid}/results/?format=xml")
                self.assertEqual(bad.status_code, 400)


class NodeCatalogueApiTests(APITestCase):
    def test_nodes_endpoint_exposes_catalogue(self):
        r = self.client.get("/api/nodes/")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.content)
        self.assertIn("nodes", r.data)
        self.assertIn("port_colors", r.data)
        by_type = {n["type"]: n for n in r.data["nodes"]}
        # filter is polymorphic: its in/out ports pass the payload type through
        self.assertEqual(by_type["filter"]["passthrough"], ["in", "out"])
        self.assertEqual(by_type["detect"]["outputs"], {"detections": "detections"})
        self.assertTrue(by_type["source.file"]["is_source"])
