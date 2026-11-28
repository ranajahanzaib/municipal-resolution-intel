from __future__ import annotations
import argparse
import json
import logging
from pathlib import Path
import csv
import hashlib
import time
from datetime import datetime, timezone
from .ingest import fetch
from .normalize import normalize_text
from .analysis import scores, exact_templates, taxonomy
from .datasets import SocrataDatasetAdapter

def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(prog="resolution-intel")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest"); ingest.add_argument("--dataset", default="erm2-nwe9"); ingest.add_argument("--domain", default="data.cityofnewyork.us"); ingest.add_argument("--adapter-config"); ingest.add_argument("--start"); ingest.add_argument("--end"); ingest.add_argument("--agency"); ingest.add_argument("--limit", type=int, default=1000); ingest.add_argument("--output", default="data/bronze/nyc311.jsonl")
    pipeline = sub.add_parser("pipeline"); pipeline.add_argument("--input", default="data/bronze/nyc311.jsonl"); pipeline.add_argument("--output", default="data/silver/nyc311-analysis.jsonl")
    embed = sub.add_parser("embed"); embed.add_argument("--input", default="data/silver/nyc311-analysis.jsonl"); embed.add_argument("--output", default="data/gold/embeddings"); embed.add_argument("--model", required=True); embed.add_argument("--revision", required=True); embed.add_argument("--batch-size", type=int, default=128); embed.add_argument("--device")
    analyze = sub.add_parser("cluster-project", aliases=["analyze"]); analyze.add_argument("--embeddings", required=True); analyze.add_argument("--seed", type=int, default=42); analyze.add_argument("--neighbors", type=int, default=15); analyze.add_argument("--min-dist", type=float, default=0.1); analyze.add_argument("--min-cluster-size", type=int, default=15); analyze.add_argument("--metric", default="cosine"); analyze.add_argument("--max-points", type=int)
    index = sub.add_parser("index"); index.add_argument("--embeddings", required=True); index.add_argument("--url", default=None); index.add_argument("--collection"); index.add_argument("--batch-size", type=int, default=256)
    near = sub.add_parser("detect-templates"); near.add_argument("--input", default="data/silver/nyc311-analysis.jsonl"); near.add_argument("--output", default="data/gold/templates"); near.add_argument("--char-threshold", type=float, default=0.82); near.add_argument("--token-threshold", type=float, default=0.72); near.add_argument("--bucket-cap", type=int, default=256); near.add_argument("--candidate-cap", type=int, default=250000)
    args = parser.parse_args()
    if args.command == "ingest":
        import os
        adapter = SocrataDatasetAdapter.from_json(args.adapter_config) if args.adapter_config else SocrataDatasetAdapter.nyc_311(args.dataset, args.domain)
        print(json.dumps({"records_added": fetch(adapter.dataset_id, args.start, args.end, args.agency, args.limit, args.output, os.getenv("SOCRATA_APP_TOKEN"), adapter)}))
    elif args.command == "embed":
        from .ml import embed_texts
        print(json.dumps(embed_texts(args.input, args.output, args.model, args.revision, args.batch_size, args.device), indent=2))
    elif args.command in {"cluster-project", "analyze"}:
        from .ml import project_and_cluster
        print(json.dumps(project_and_cluster(args.embeddings, args.seed, args.neighbors, args.min_dist, args.min_cluster_size, args.metric, args.max_points), indent=2))
    elif args.command == "index":
        import os
        from .ml import index_qdrant
        print(json.dumps(index_qdrant(args.embeddings, args.url or os.getenv("QDRANT_URL", "http://localhost:6333"), args.collection, args.batch_size), indent=2))
    elif args.command == "detect-templates":
        from .templates import detect_near_templates
        source = Path(args.input)
        target = Path(args.output)
        target.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        descriptions: dict[str, str] = {}
        with source.open(encoding="utf-8") as input_file:
            for line in input_file:
                row = json.loads(line)
                text = row.get("template_text")
                if text:
                    text_id = hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]
                    descriptions.setdefault(text_id, text)
        result = detect_near_templates(descriptions, args.char_threshold, args.token_threshold, args.bucket_cap, args.candidate_cap)
        outputs = {"pairs": target / "near-template-pairs.jsonl", "groups": target / "near-template-groups.jsonl"}
        for key, path in outputs.items():
            temporary = path.with_suffix(path.suffix + ".tmp")
            with temporary.open("w", encoding="utf-8") as output_file:
                for row in result[key]:
                    output_file.write(json.dumps(row, ensure_ascii=False) + "\n")
            temporary.replace(path)
        manifest = {"stage": "near-template-detection", "methodology_version": "simhash-lsh-0.1", "input_path": str(source), "input_sha256": file_sha256(source), "unique_description_count": len(descriptions), "pair_output": str(outputs["pairs"]), "group_output": str(outputs["groups"]), "pair_output_sha256": file_sha256(outputs["pairs"]), "group_output_sha256": file_sha256(outputs["groups"]), "duration_seconds": round(time.monotonic() - started, 3), **{key: value for key, value in result.items() if key not in {"pairs", "groups"}}}
        manifest_path = target / "manifest.json"
        temporary_manifest = manifest_path.with_suffix(".json.tmp")
        temporary_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        temporary_manifest.replace(manifest_path)
        print(json.dumps(manifest, indent=2))
    else:
        source = Path(args.input); target = Path(args.output); target.parent.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        source_digest = file_sha256(source)
        if source.suffix.casefold() == ".csv":
            source_rows = csv.DictReader(source.open(encoding="utf-8-sig", newline=""))
        elif source.suffix.casefold() in {".parquet", ".pq"}:
            try:
                import polars as pl
            except ImportError as exc:
                raise RuntimeError("Parquet input requires the data dependencies: run `uv sync`") from exc
            source_rows = iter(pl.read_parquet(source).to_dicts())
        else:
            source_rows = (json.loads(line) for line in source.open(encoding="utf-8"))
        records = []
        for source_row in source_rows:
            row = dict(source_row)
            forms = normalize_text(row.get("resolution_description"))
            row["redacted_text"] = forms.redacted_text
            row["normalized_text"] = forms.normalized_text
            row["template_text"] = forms.template_text
            row["embedding_text"] = forms.embedding_text
            row["redaction_count"] = forms.redaction_count
            row["taxonomy_labels"] = taxonomy(forms.normalized_text)
            row.pop("resolution_description", None)
            records.append(row)
        templates = exact_templates([str(row.get("template_text", "")) for row in records])
        counts: dict[str, int] = {str(template["template"]): int(str(template["count"])) for template in templates}
        temporary_target = target.with_suffix(target.suffix + ".tmp")
        with temporary_target.open("w", encoding="utf-8") as output_file:
            for row in records:
                t_key = str(row.get("template_text") or "")
                count = counts.get(t_key, 1)
                row["exact_template_count"] = count
                row.update(scores(row["normalized_text"], exact_count=count))
                output_file.write(json.dumps(row, ensure_ascii=False) + "\n")
        output_digest = file_sha256(temporary_target)
        temporary_target.replace(target)
        manifest = {
            "stage": "normalize-score",
            "methodology_version": "rules-0.2",
            "input_path": str(source),
            "input_sha256": source_digest,
            "output_path": str(target),
            "output_sha256": output_digest,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "record_count": len(records),
            "unique_description_count": len({row["template_text"] for row in records if row["template_text"]}),
            "exact_template_count": len(templates),
            "duration_seconds": round(time.monotonic() - started, 3),
        }
        manifest_path = target.with_suffix(target.suffix + ".manifest.json")
        temporary_manifest = manifest_path.with_suffix(manifest_path.suffix + ".tmp")
        temporary_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        temporary_manifest.replace(manifest_path)
        print(json.dumps(manifest, indent=2))

if __name__ == "__main__":
    main()
