import unittest
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from resolution_intel.analysis import exact_templates, scores, taxonomy
from resolution_intel.normalize import normalize_text

class AnalysisTests(unittest.TestCase):
    def test_redacts_common_identifiers_and_preserves_negation(self):
        result = normalize_text("NOT repaired on 2025-03-01. Call 212-555-0199; case #123456")
        self.assertIn("<DATE>", result.redacted_text)
        self.assertIn("<PHONE>", result.redacted_text)
        self.assertIn("<REFERENCE_ID>", result.redacted_text)
        self.assertIn("not", result.normalized_text)

    def test_missing_is_not_scored_as_boilerplate(self):
        result = scores("")
        self.assertEqual(result["interpretation"], "missing")
        self.assertEqual(result["boilerplate_score"], 0.0)

    def test_text_signals_are_distinct(self):
        result = scores("Inspector visited the site and repaired the broken gate")
        self.assertIn("information_score", result)
        self.assertIn("boilerplate_score", result)
        self.assertNotEqual(result["information_score"], result["boilerplate_score"])
        self.assertEqual(result["action_terms"], ["repaired", "visited"])

    def test_exact_templates_count_only_repeated_nonempty_text(self):
        self.assertEqual(exact_templates(["same", "same", "", "other"]), [{"template": "same", "count": 2}])


    def test_pipeline_does_not_copy_raw_description_into_silver(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "input.jsonl"
            output = Path(temp_dir) / "output.jsonl"
            source.write_text(json.dumps({"unique_key": "test", "resolution_description": "Call 212-555-0100"}) + "\n", encoding="utf-8")
            env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "apps/api")}
            subprocess.run([sys.executable, "-m", "resolution_intel.cli", "pipeline", "--input", str(source), "--output", str(output)], check=True, env=env, capture_output=True, text=True)
            record = json.loads(output.read_text(encoding="utf-8"))
            self.assertNotIn("resolution_description", record)
            self.assertIn("<PHONE>", record["redacted_text"])


    def test_embedding_catalog_deduplicates_text_and_preserves_request_mapping(self):
        from resolution_intel.ml import _build_text_catalog
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "silver.jsonl"
            database = Path(temp_dir) / "catalog.sqlite3"
            source.write_text("\n".join([
                json.dumps({"unique_key": "1", "embedding_text": "normalized action", "agency": "A"}),
                json.dumps({"unique_key": "2", "embedding_text": "normalized action", "agency": "B"}),
                json.dumps({"unique_key": "3", "embedding_text": "other language", "agency": "A"}),
            ]) + "\n", encoding="utf-8")
            self.assertEqual(_build_text_catalog(source, database), (2, 3))


    def test_repetition_and_information_signals_are_independent(self):
        text = "Inspector inspected the property and repaired the broken gate"
        once = scores(text, exact_count=1)
        repeated = scores(text, exact_count=100)
        self.assertEqual(once["information_score"], repeated["information_score"])
        self.assertGreater(repeated["boilerplate_score"], once["boilerplate_score"])

    def test_information_score_does_not_reward_extra_length_alone(self):
        concise = scores("Inspector inspected the property")
        longer = scores("Inspector inspected the property and recorded several additional words without action cues")
        self.assertEqual(concise["information_score"], longer["information_score"])

    def test_taxonomy_exposes_evidence(self):
        match = taxonomy("Inspector inspected the property")
        labels = {entry["label"] for entry in match}
        self.assertIn("inspection_performed", labels)
        self.assertTrue(any(entry["evidence"] for entry in match))

    def test_near_templates_groups_similar_text_and_reports_candidate_limits(self):
        from resolution_intel.templates import detect_near_templates
        result = detect_near_templates({
            "a": "The department inspected the location and completed the requested repair.",
            "b": "The department inspected the location and completed requested repair.",
            "c": "Garbage collection was scheduled for next Tuesday.",
        })
        self.assertEqual(len(result["groups"]), 1)
        self.assertEqual(set(result["groups"][0]["member_text_ids"]), {"a", "b"})
        self.assertEqual(result["accepted_pair_count"], 1)
        self.assertIn("candidate_cap_reached", result)

    def test_near_template_cli_writes_hashed_manifest_and_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "silver.jsonl"
            output = Path(temp_dir) / "templates"
            source.write_text("\n".join([
                json.dumps({"template_text": "Crew inspected the location and fixed the broken gate."}),
                json.dumps({"template_text": "Crew inspected the location and fixed broken gate."}),
            ]) + "\n", encoding="utf-8")
            env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "apps/api")}
            subprocess.run([sys.executable, "-m", "resolution_intel.cli", "detect-templates", "--input", str(source), "--output", str(output)], check=True, env=env, capture_output=True, text=True)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["unique_description_count"], 2)
            self.assertEqual(manifest["accepted_pair_count"], 1)
            self.assertTrue(manifest["pair_output_sha256"])

if __name__ == "__main__": unittest.main()
