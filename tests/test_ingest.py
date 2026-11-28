import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from resolution_intel.datasets import SocrataDatasetAdapter
from resolution_intel.ingest import fetch

class IngestionTests(unittest.TestCase):
    def test_adapter_maps_source_fields_to_canonical_names(self):
        adapter = SocrataDatasetAdapter(
            "sample-city",
            "data.example.gov",
            "abcd-1234",
            {"unique_key": "request_id", "created_date": "opened_at", "resolution_description": "closing_note"},
        )
        self.assertEqual(adapter.fields["unique_key"], "request_id")


    def test_resume_truncates_uncheckpointed_page_before_retry(self):
        adapter = SocrataDatasetAdapter.nyc_311()
        selected = {"unique_key": "unique_key", "created_date": "created_date", "resolution_description": "resolution_description"}
        query = {"adapter": adapter.adapter_id, "domain": adapter.domain, "dataset": adapter.dataset_id, "start": "2025-01-01", "end": "2025-02-01", "agency": None, "fields": selected}
        metadata = [{"fieldName": name} for name in selected.values()]
        first = {"unique_key": "001", "created_date": "2025-01-03T10:00:00.000", "resolution_description": "First"}
        second = {"unique_key": "002", "created_date": "2025-01-04T10:00:00.000", "resolution_description": "Second"}
        first_line = (json.dumps(first) + "\n").encode("utf-8")
        uncommitted_line = (json.dumps(second) + "\n").encode("utf-8")
        pages = [json.dumps(metadata).encode(), json.dumps([second]).encode(), b"[]"]

        def open_response(request, timeout=None, **kwargs):
            return io.BytesIO(pages.pop(0))

        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "resume.jsonl"
            snapshot.write_bytes(first_line + uncommitted_line)
            checkpoint = snapshot.with_suffix(".jsonl.checkpoint.json")
            checkpoint.write_text(json.dumps({"last_key": "001", "count": 1, "byte_offset": len(first_line), "query": query}))
            with patch("resolution_intel.ingest.urllib.request.urlopen", side_effect=open_response):
                added = fetch(start="2025-01-01", end="2025-02-01", limit=1, output=str(snapshot))
            self.assertEqual(added, 1)
            rows = [json.loads(line) for line in snapshot.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([row["unique_key"] for row in rows], ["001", "002"])

    def test_socrata_ingestion_writes_checkpoint_and_verified_manifest(self):
        fields = ["unique_key", "created_date", "resolution_description"]
        metadata = [{"fieldName": name} for name in fields]
        response_pages = [
            json.dumps(metadata).encode(),
            json.dumps([{"unique_key": "001", "created_date": "2025-01-03T10:00:00.000", "resolution_description": "Crew repaired the sidewalk."}]).encode(),
        ]

        def open_response(request, timeout=None, **kwargs):
            return io.BytesIO(response_pages.pop(0))

        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "source.jsonl"
            with patch("resolution_intel.ingest.urllib.request.urlopen", side_effect=open_response):
                added = fetch(start="2025-01-01", end="2025-02-01", limit=10, output=str(snapshot))
            self.assertEqual(added, 1)
            row = json.loads(snapshot.read_text(encoding="utf-8"))
            self.assertEqual(row["unique_key"], "001")
            manifest_path = snapshot.with_suffix(".jsonl.manifest.json")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["rows_added_this_run"], 1)
            self.assertEqual(manifest["sha256"], hashlib.sha256(snapshot.read_bytes()).hexdigest())
            checkpoint = json.loads(snapshot.with_suffix(".jsonl.checkpoint.json").read_text(encoding="utf-8"))
            self.assertEqual(checkpoint["last_key"], "001")

if __name__ == "__main__":
    unittest.main()
