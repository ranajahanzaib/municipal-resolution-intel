import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from resolution_intel.api import app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.test_dir = tempfile.TemporaryDirectory()
        self.silver_path = Path(self.test_dir.name) / "test-silver.jsonl"
        self.manifest_path = self.silver_path.with_suffix(".jsonl.manifest.json")

        self.records = [
            {
                "unique_key": "REQ-001",
                "created_date": "2025-01-15T10:00:00.000",
                "agency": "DOT",
                "agency_name": "Department of Transportation",
                "complaint_type": "Street Condition",
                "borough": "MANHATTAN",
                "status": "Closed",
                "redacted_text": "The Department of Transportation repaired the pothole.",
                "normalized_text": "the department of transportation repaired the pothole.",
                "template_text": "the department of transportation repaired the pothole.",
                "embedding_text": "the department of transportation repaired the pothole.",
                "information_score": 0.85,
                "boilerplate_score": 0.15,
                "exact_template_count": 2,
                "redaction_count": 0,
                "taxonomy_labels": [{"label": "action_taken", "evidence": "repaired", "confidence": 0.8}],
            },
            {
                "unique_key": "REQ-002",
                "created_date": "2025-01-16T11:00:00.000",
                "agency": "DOT",
                "agency_name": "Department of Transportation",
                "complaint_type": "Street Condition",
                "borough": "MANHATTAN",
                "status": "Closed",
                "redacted_text": "The Department of Transportation repaired the pothole.",
                "normalized_text": "the department of transportation repaired the pothole.",
                "template_text": "the department of transportation repaired the pothole.",
                "embedding_text": "the department of transportation repaired the pothole.",
                "information_score": 0.85,
                "boilerplate_score": 0.15,
                "exact_template_count": 2,
                "redaction_count": 0,
                "taxonomy_labels": [{"label": "action_taken", "evidence": "repaired", "confidence": 0.8}],
            },
            {
                "unique_key": "REQ-003",
                "created_date": "2025-01-17T12:00:00.000",
                "agency": "DSNY",
                "agency_name": "Department of Sanitation",
                "complaint_type": "Dirty Conditions",
                "borough": "BROOKLYN",
                "status": "Closed",
                "redacted_text": "The Department of Sanitation cleaned the lot on <DATE>.",
                "normalized_text": "the department of sanitation cleaned the lot on <date>.",
                "template_text": "the department of sanitation cleaned the lot on <date>.",
                "embedding_text": "the department of sanitation cleaned the lot on <date>.",
                "information_score": 0.65,
                "boilerplate_score": 0.35,
                "exact_template_count": 1,
                "redaction_count": 1,
                "taxonomy_labels": [{"label": "action_taken", "evidence": "cleaned", "confidence": 0.8}],
            },
            {
                "unique_key": "REQ-004",
                "created_date": "2025-01-18T13:00:00.000",
                "agency": "DSNY",
                "agency_name": "Department of Sanitation",
                "complaint_type": "Dirty Conditions",
                "borough": "BROOKLYN",
                "status": "Closed",
                "redacted_text": "",
                "normalized_text": "",
                "template_text": "",
                "embedding_text": "",
                "information_score": 0.0,
                "boilerplate_score": 0.0,
                "exact_template_count": 1,
                "redaction_count": 0,
                "taxonomy_labels": [],
            },
        ]
        with self.silver_path.open("w", encoding="utf-8") as f:
            for r in self.records:
                f.write(json.dumps(r) + "\n")
        self.manifest_path.write_text(json.dumps({"output_sha256": "fake-hash"}), encoding="utf-8")

    def tearDown(self):
        self.test_dir.cleanup()

    def test_health(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "ok")

    def test_overview_with_data(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/overview")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["records"], 4)
            self.assertEqual(data["descriptions"], 3)
            self.assertEqual(data["agencies"], 2)
            self.assertEqual(data["templates"], 2)

    def test_ready(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/ready")
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.json()["ready"])

    def test_filters(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/filters")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertIn("DOT", data["agencies"])
            self.assertIn("DSNY", data["agencies"])
            self.assertIn("MANHATTAN", data["boroughs"])

    def test_resolutions(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/resolutions?limit=2")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["total"], 4)
            self.assertEqual(len(data["items"]), 2)

    def test_resolution_by_key(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/resolutions/REQ-001")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["agency"], "DOT")

            res404 = self.client.get("/api/v1/resolutions/NON-EXISTENT")
            self.assertEqual(res404.status_code, 404)

    def test_spectrum(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/spectrum")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertTrue(data["available"])
            self.assertEqual(data["unique_templates"], 2)
            self.assertEqual(data["request_volume"], 3)

    def test_templates(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/templates")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            # REQ-001 and REQ-002 share the template -> count 2
            self.assertEqual(len(data["items"]), 1)
            self.assertEqual(data["items"][0]["count"], 2)

    def test_timeline(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/timeline")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(len(data["items"]), 1)
            self.assertEqual(data["items"][0]["month"], "2025-01")

    def test_data_quality(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/data-quality")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["record_count"], 4)
            self.assertEqual(data["missing_descriptions"], 1)
            self.assertEqual(data["records_with_redaction"], 1)

    def test_search_lexical_fallback(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/search?q=pothole")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["mode"], "lexical_degraded")
            self.assertGreater(len(data["items"]), 0)

    def test_export_csv(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/export.csv")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.headers["content-type"], "text/csv; charset=utf-8")
            self.assertIn("REQ-001", res.text)
            self.assertIn("pothole", res.text)

    def test_compare(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/compare?agency_a=DOT&agency_b=DSNY")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertIn("DOT", data["agencies"])
            self.assertIn("DSNY", data["agencies"])

    def test_agencies(self):
        with patch("resolution_intel.api.DATA_PATH", self.silver_path):
            res = self.client.get("/api/v1/agencies")
            self.assertEqual(res.status_code, 200)
            items = res.json()["items"]
            agencies = [item["agency"] for item in items]
            self.assertIn("DOT", agencies)
            self.assertIn("DSNY", agencies)
