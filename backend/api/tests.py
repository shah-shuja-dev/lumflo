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
