"""Read-only API over locally generated silver/gold artifacts."""
from __future__ import annotations
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
import csv
import hashlib
import io
from datetime import datetime, timezone
import logging
import re
from fastapi.middleware.cors import CORSMiddleware
import random
import math

DATA_PATH = Path(os.getenv("RESOLUTION_DATA_PATH", "data/silver/nyc311-analysis.jsonl"))
EMBEDDING_DIR = Path(os.getenv("RESOLUTION_EMBEDDING_DIR", "data/gold/embeddings"))
QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "")
logger = logging.getLogger("resolution_intel.api")
app = FastAPI(title="Resolution Intelligence API", version="0.1.0", description="Exploration of reported municipal resolution language; not verified outcomes.")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","), allow_methods=["GET"], allow_headers=["*"])

@lru_cache(maxsize=2)
def _read_records(path: str, modified_ns: int, file_size: int) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as source:
        for line in source:
            try: result.append(json.loads(line))
            except json.JSONDecodeError: continue
    return result

def records() -> list[dict[str, Any]]:
    if not DATA_PATH.exists(): return []
    stat = DATA_PATH.stat()
    return _read_records(str(DATA_PATH), stat.st_mtime_ns, stat.st_size)

def _active_embedding_dir() -> Path:
    if (EMBEDDING_DIR / "manifest.json").exists():
        return EMBEDDING_DIR
    candidates = list(EMBEDDING_DIR.glob("*/manifest.json"))
    if not candidates:
        raise FileNotFoundError("No embedding manifest is available")
    return max((path.parent for path in candidates), key=lambda path: (path / "manifest.json").stat().st_mtime_ns)

@lru_cache(maxsize=2)
def _load_query_model(model_id: str, revision: str) -> Any:
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(model_id, revision=revision)

@lru_cache(maxsize=2)
def _qdrant_client(url: str) -> Any:
    from qdrant_client import QdrantClient
    return QdrantClient(url=url, timeout=10)

def _active_analysis_dir() -> Path:
    candidates = list(EMBEDDING_DIR.glob("*/analysis/*/manifest.json"))
    if not candidates:
        raise FileNotFoundError("No projection and clustering artifact is available")
    return max((path.parent for path in candidates), key=lambda path: (path / "manifest.json").stat().st_mtime_ns)

def filtered(q: str | None = None, agency: str | None = None, start: str | None = None, end: str | None = None) -> list[dict[str, Any]]:
    rows = records()
    if agency: rows = [r for r in rows if r.get("agency") == agency]
    if start: rows = [r for r in rows if str(r.get("created_date", ""))[:10] >= start]
    if end: rows = [r for r in rows if str(r.get("created_date", ""))[:10] < end]
    if q: rows = [r for r in rows if q.casefold() in str(r.get("redacted_text", "")).casefold()]
    return rows

@app.get("/health")
@app.get("/api/v1/health")
def health() -> dict[str, Any]: return {"status": "ok", "records_loaded": len(records()), "artifact": str(DATA_PATH), "data_ready": DATA_PATH.exists()}

@app.get("/api/v1/overview")
def overview() -> dict[str, Any]:
    rows = records(); descriptions = [r for r in rows if r.get("redacted_text")]
    if not rows: return {"records": 0, "descriptions": 0, "agencies": 0, "templates": 0, "message": "Ingest and process a dataset to populate this view."}
    return {"records": len(rows), "descriptions": len(descriptions), "agencies": len(set(r.get("agency") for r in rows if r.get("agency"))), "templates": len(set(r.get("template_text") for r in descriptions)), "mean_information_score": round(sum(float(r.get("information_score", 0)) for r in descriptions)/len(descriptions), 3) if descriptions else None, "source_note": "Observed text records only; not a measure of successful resolution."}

@app.get("/api/v1/ready")
def ready() -> dict[str, Any]:
    ready_state = DATA_PATH.exists()
    return {"ready": True, "data_ready": ready_state, "records_loaded": len(records()), "message": "API is available; lexical search works without a vector index."}

@app.get("/api/v1/filters")
def filter_values() -> dict[str, Any]:
    rows = records()
    return {
        "agencies": sorted({str(row["agency"]) for row in rows if row.get("agency")}),
        "complaint_types": sorted({str(row["complaint_type"]) for row in rows if row.get("complaint_type")}),
        "boroughs": sorted({str(row["borough"]) for row in rows if row.get("borough")}),
        "date_start": min((str(row["created_date"])[:10] for row in rows if row.get("created_date")), default=None),
        "date_end": max((str(row["created_date"])[:10] for row in rows if row.get("created_date")), default=None),
    }

@app.get("/api/v1/timeline")
def timeline(agency: str | None = None) -> dict[str, Any]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for row in records():
        if agency and row.get("agency") != agency:
            continue
        created = str(row.get("created_date") or "")
        if len(created) < 7:
            continue
        buckets.setdefault(created[:7], []).append(row)
    return {"interval": "month", "agency": agency, "items": [
        {"month": month, "requests": len(values), "with_descriptions": sum(bool(row.get("redacted_text")) for row in values), "mean_information_score": round(sum(float(row.get("information_score", 0)) for row in values if row.get("redacted_text")) / max(1, sum(bool(row.get("redacted_text")) for row in values)), 3)}
        for month, values in sorted(buckets.items())
    ], "interpretation": "Language measurements over time; changes do not establish changes in service quality."}

@app.get("/api/v1/data-quality")
def data_quality() -> dict[str, Any]:
    rows = records()
    identifiers = [str(row.get("unique_key")) for row in rows if row.get("unique_key")]
    descriptions = [row for row in rows if row.get("redacted_text")]
    dates = [str(row.get("created_date"))[:10] for row in rows if row.get("created_date")]
    redacted_records = sum(int(row.get("redaction_count", 0) or 0) > 0 for row in rows)
    return {
        "record_count": len(rows),
        "unique_request_ids": len(set(identifiers)),
        "duplicate_request_rows": len(identifiers) - len(set(identifiers)),
        "missing_request_ids": len(rows) - len(identifiers),
        "missing_descriptions": len(rows) - len(descriptions),
        "description_coverage": round(len(descriptions) / len(rows), 4) if rows else None,
        "records_with_redaction": redacted_records,
        "date_start": min(dates, default=None),
        "date_end": max(dates, default=None),
        "agency_count": len({row.get("agency") for row in rows if row.get("agency")}),
        "distinct_templates": len({row.get("template_text") for row in descriptions}),
        "source_note": "Computed from the loaded silver artifact; redaction coverage cannot measure missed sensitive text.",
    }

@app.get("/api/v1/spectrum")
def spectrum(limit: int = Query(5000, ge=10, le=10000), agency: str | None = None) -> dict[str, Any]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in filtered(agency=agency):
        text = str(row.get("template_text") or "")
        if not text:
            continue
        group = grouped.setdefault(text, {"text_id": hashlib.sha256(text.encode("utf-8")).hexdigest(), "template_text": text, "requests": 0, "information_score": float(row.get("information_score", 0)), "boilerplate_score": float(row.get("boilerplate_score", 0))})
        group["requests"] += 1
    values = sorted(grouped.values(), key=lambda item: item["text_id"])
    total = len(values)
    request_volume = sum(int(item["requests"]) for item in values)
    if total > limit:
        stride = total / limit
        values = [values[min(int(i * stride), total - 1)] for i in range(limit)]
    return {"available": bool(values), "items": values, "unique_templates": total, "request_volume": request_volume, "shown_templates": len(values), "sampled": total > len(values), "sampling": "deterministic hash order, evenly spaced" if total > len(values) else "complete", "score_note": "Both axes are uncalibrated rules. Request volume is shown separately; neither score is a service outcome."}

@app.get("/api/v1/atlas")
def atlas(limit: int = Query(2000, ge=10, le=10000)) -> dict[str, Any]:
    try:
        import pyarrow as pa
        import pyarrow.dataset as ds
        import pyarrow.parquet as pq
    except ImportError:
        return {"available": False, "reason": "Parquet support is unavailable"}
    try:
        analysis_dir = _active_analysis_dir()
        manifest = json.loads((analysis_dir / "manifest.json").read_text(encoding="utf-8"))
        embedding_dir = analysis_dir.parents[1]
        embedding_manifest = json.loads((embedding_dir / "manifest.json").read_text(encoding="utf-8"))
        silver_manifest_path = DATA_PATH.with_suffix(DATA_PATH.suffix + ".manifest.json")
        silver_manifest = json.loads(silver_manifest_path.read_text(encoding="utf-8"))
        if embedding_manifest.get("source_sha256") != silver_manifest.get("output_sha256"):
            return {"available": False, "reason": "Projection was generated from a different data snapshot"}
        projection_path = analysis_dir / "projection_umap.parquet"
        metadata = pq.read_metadata(projection_path)
        population = metadata.num_rows
        scanner = ds.dataset(projection_path, format="parquet").scanner(batch_size=1024)
        rng = random.Random(int(manifest.get("seed", 42)))
        reservoir: list[dict[str, Any]] = []
        seen = 0
        for batch in scanner.to_batches():
            for row in batch.to_pylist():
                seen += 1
                if len(reservoir) < limit:
                    reservoir.append(row)
                else:
                    slot = rng.randrange(seen)
                    if slot < limit:
                        reservoir[slot] = row
        ids = [row["text_id"] for row in reservoir]
        cluster_dataset = ds.dataset(analysis_dir / "clusters.parquet", format="parquet")
        cluster_table = cluster_dataset.to_table(filter=ds.field("text_id").isin(ids)) if ids else pa.table({"text_id": [], "cluster_id": []})
        clusters = {row["text_id"]: int(row["cluster_id"]) for row in cluster_table.to_pylist()}
        records_by_text: dict[str, dict[str, Any]] = {}
        counts: dict[str, int] = {}
        for row in records():
            text = str(row.get("embedding_text") or row.get("normalized_text") or "")
            if not text:
                continue
            text_id = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if text_id in ids:
                records_by_text.setdefault(text_id, row)
                counts[text_id] = counts.get(text_id, 0) + 1
        points = []
        for row in reservoir:
            text_id = row["text_id"]
            text_row = records_by_text.get(text_id, {})
            points.append({"text_id": text_id, "x": float(row["x"]), "y": float(row["y"]), "cluster_id": clusters.get(text_id, -1), "requests": counts.get(text_id, 0), "complaint_type": text_row.get("complaint_type"), "redacted_text": text_row.get("redacted_text")})
        return {"available": True, "model_run_id": manifest.get("parent_model_run_id"), "projection_run_id": manifest.get("model_run_id"), "population": population, "shown": len(points), "sampled": population > len(points), "points": points, "caveat": manifest.get("projection_caveat")}
    except FileNotFoundError as exc:
        return {"available": False, "reason": str(exc)}

@app.get("/api/v1/resolutions")
def resolutions(q: str | None = None, agency: str | None = None, start: str | None = None, end: str | None = None, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> dict[str, Any]:
    rows = filtered(q, agency, start, end); rows.sort(key=lambda r: str(r.get("created_date", "")), reverse=True)
    return {"total": len(rows), "items": [{k: r.get(k) for k in ("unique_key", "created_date", "agency", "agency_name", "complaint_type", "status", "borough", "redacted_text", "boilerplate_score", "information_score", "exact_template_count", "taxonomy_labels")} for r in rows[offset:offset+limit]]}

def _active_cluster_rows() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    import pyarrow.dataset as ds
    analysis_dir = _active_analysis_dir()
    analysis_manifest = json.loads((analysis_dir / "manifest.json").read_text(encoding="utf-8"))
    embedding_manifest = json.loads((analysis_dir.parents[1] / "manifest.json").read_text(encoding="utf-8"))
    silver_manifest_path = DATA_PATH.with_suffix(DATA_PATH.suffix + ".manifest.json")
    silver_manifest = json.loads(silver_manifest_path.read_text(encoding="utf-8"))
    if embedding_manifest.get("source_sha256") != silver_manifest.get("output_sha256"):
        raise FileNotFoundError("Model artifacts were generated from a different data snapshot")
    clusters = ds.dataset(analysis_dir / "clusters.parquet", format="parquet").to_table().to_pylist()
    return clusters, analysis_manifest

@app.get("/api/v1/anomalies")
def anomalies(limit: int = Query(30, ge=1, le=100)) -> dict[str, Any]:
    try:
        clusters, manifest = _active_cluster_rows()
    except (FileNotFoundError, ImportError):
        return {"available": False, "items": [], "reason": "No current HDBSCAN outlier artifact is available"}
    ranked = [row for row in clusters if row.get("outlier_score") is not None and math.isfinite(float(row["outlier_score"]))]
    ranked.sort(key=lambda row: float(row["outlier_score"]), reverse=True)
    by_text: dict[str, dict[str, Any]] = {}
    request_counts: dict[str, int] = {}
    for row in records():
        text = str(row.get("embedding_text") or row.get("normalized_text") or "")
        if not text:
            continue
        text_id = hashlib.sha256(text.encode("utf-8")).hexdigest()
        by_text.setdefault(text_id, row)
        request_counts[text_id] = request_counts.get(text_id, 0) + 1
    items = []
    for cluster in ranked[:limit]:
        text_id = cluster["text_id"]
        source = by_text.get(text_id, {})
        items.append({"text_id": text_id, "method": "HDBSCAN outlier score", "reference_population": manifest.get("point_count"), "outlier_score": float(cluster["outlier_score"]), "cluster_id": int(cluster["cluster_id"]), "membership_strength": float(cluster.get("membership_strength", 0)), "request_count": request_counts.get(text_id, 0), "agency": source.get("agency"), "complaint_type": source.get("complaint_type"), "redacted_text": source.get("redacted_text"), "review_status": "unreviewed"})
    return {"available": True, "model_run_id": manifest.get("model_run_id"), "method": "HDBSCAN outlier scores over the current embedded description population", "items": items, "caveat": "Statistical outliers are review candidates, not evidence of error, misconduct, or failed service."}

@app.get("/api/v1/anomalies/{text_id}")
def anomaly_detail(text_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{64}", text_id):
        raise HTTPException(status_code=422, detail="text_id must be a SHA-256 text identifier")
    try:
        clusters, manifest = _active_cluster_rows()
    except (FileNotFoundError, ImportError) as exc:
        raise HTTPException(status_code=404, detail="No current outlier artifact is available") from exc
    cluster = next((row for row in clusters if row["text_id"] == text_id), None)
    if cluster is None:
        raise HTTPException(status_code=404, detail="No outlier record found in the current model run")
    source = next((row for row in records() if hashlib.sha256(str(row.get("embedding_text") or row.get("normalized_text") or "").encode("utf-8")).hexdigest() == text_id), {})
    return {"text_id": text_id, "method": "HDBSCAN outlier score", "reference_population": manifest.get("point_count"), "outlier_score": cluster.get("outlier_score"), "cluster_id": cluster.get("cluster_id"), "membership_strength": cluster.get("membership_strength"), "agency": source.get("agency"), "complaint_type": source.get("complaint_type"), "redacted_text": source.get("redacted_text"), "review_status": "unreviewed", "caveat": "Statistical rarity is not evidence of error, misconduct, or service failure."}

@app.get("/api/v1/search")
def search(q: str = Query(min_length=2, max_length=1000), agency: str | None = None, limit: int = Query(20, ge=1, le=100)) -> dict[str, Any]:
    """Hybrid reciprocal-rank search; falls back to lexical ranking when vectors are unavailable."""
    terms = set(re.findall(r"[\w'-]+", q.casefold()))
    rows = filtered(agency=agency)
    lexical = []
    for row in rows:
        text = str(row.get("normalized_text") or row.get("redacted_text") or "").casefold()
        matched = sum(term in set(re.findall(r"[\w'-]+", text)) for term in terms)
        if matched:
            lexical.append((row, matched / max(len(terms), 1)))
    lexical.sort(key=lambda item: item[1], reverse=True)
    lexical_rank = {str(row.get("unique_key")): rank for rank, (row, _) in enumerate(lexical[:500], start=1)}
    vector_rank: dict[str, tuple[int, float]] = {}
    vector_mode = False
    try:
        active_embeddings = _active_embedding_dir()
        manifest = json.loads((active_embeddings / "manifest.json").read_text(encoding="utf-8"))
        silver_manifest_path = DATA_PATH.with_suffix(DATA_PATH.suffix + ".manifest.json")
        silver_manifest = json.loads(silver_manifest_path.read_text(encoding="utf-8"))
        if manifest.get("source_sha256") != silver_manifest.get("output_sha256"):
            raise RuntimeError("Vector index was built from a different silver snapshot")
        index = json.loads((active_embeddings / "qdrant-index.json").read_text(encoding="utf-8"))
        collection = QDRANT_COLLECTION or index["collection"]
        from qdrant_client import models
        model = _load_query_model(manifest["model_id"], manifest["model_revision"])
        query_vector = model.encode_query(q, convert_to_numpy=True, normalize_embeddings=True).tolist()
        client = _qdrant_client(QDRANT_URL)
        point_filter = models.Filter(must=[models.FieldCondition(key="agencies", match=models.MatchAny(any=[agency]))]) if agency else None
        points = client.query_points(collection_name=collection, query=query_vector, query_filter=point_filter, limit=min(limit * 10, 1000), with_payload=True).points
        text_to_requests: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            text_id = hashlib.sha256(str(row.get("embedding_text") or row.get("normalized_text") or "").encode("utf-8")).hexdigest()
            text_to_requests.setdefault(text_id, []).append(row)
        rank = 0
        for point in points:
            text_id = (point.payload or {}).get("text_id")
            for row in text_to_requests.get(str(text_id), []):
                rank += 1
                vector_rank[str(row.get("unique_key"))] = (rank, float(point.score))
        vector_mode = True
    except (FileNotFoundError, ImportError, KeyError, OSError, ValueError, RuntimeError):
        pass
    except Exception:
        logger.exception("Vector search unavailable; using lexical fallback")
    rows_by_id = {str(row.get("unique_key")): row for row in rows}
    fused: list[tuple[float, str, dict[str, Any]]] = []
    for request_id in set(lexical_rank) | set(vector_rank):
        score = (1 / (60 + lexical_rank[request_id]) if request_id in lexical_rank else 0.0) + (1 / (60 + vector_rank[request_id][0]) if request_id in vector_rank else 0.0)
        fused.append((score, request_id, rows_by_id[request_id]))
    fused.sort(key=lambda item: item[0], reverse=True)
    items = []
    for score, request_id, row in fused[:limit]:
        item = {key: row.get(key) for key in ("unique_key", "created_date", "agency", "agency_name", "complaint_type", "redacted_text", "information_score", "boilerplate_score")}
        item["rank_fusion_score"] = round(score, 6)
        if request_id in vector_rank:
            item["cosine_similarity"] = round(vector_rank[request_id][1], 6)
        items.append(item)
    return {"query": q, "mode": "hybrid" if vector_mode else "lexical_degraded", "score_note": "Rank fusion and cosine similarity are ranking signals, not probabilities.", "items": items}

@app.get("/api/v1/export.csv")
def export_csv(q: str | None = None, agency: str | None = None) -> StreamingResponse:
    columns = ["unique_key", "created_date", "agency", "agency_name", "complaint_type", "status", "borough", "redacted_text", "boilerplate_score", "information_score", "exact_template_count"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in filtered(q, agency):
        safe_row = {}
        for key in columns:
            value = row.get(key, "")
            if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
                value = "'" + value
            safe_row[key] = value
        writer.writerow(safe_row)
    content = buffer.getvalue()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return StreamingResponse(iter([content]), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="resolution-intelligence-{stamp}.csv"', "X-Export-Generated-At": datetime.now(timezone.utc).isoformat(), "X-Data-Artifact": str(DATA_PATH)})

@app.get("/api/v1/templates")
def templates(limit: int = Query(30, ge=1, le=200)) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for r in records():
        text = r.get("template_text")
        if text: counts[text] = counts.get(text, 0) + 1
    return {"items": [{"text": k, "count": v} for k,v in sorted(counts.items(), key=lambda x: x[1], reverse=True) if v > 1][:limit]}

@app.get("/api/v1/compare")
def compare(agency_a: str = Query(min_length=1), agency_b: str = Query(min_length=1)) -> dict[str, Any]:
    if agency_a == agency_b:
        raise HTTPException(status_code=422, detail="Choose two different agencies")
    groups = {agency_a: {}, agency_b: {}}
    for agency in (agency_a, agency_b):
        for row in filtered(agency=agency):
            complaint = str(row.get("complaint_type") or "Unknown")
            groups[agency].setdefault(complaint, []).append(row)
    def summarize(values: list[dict[str, Any]]) -> dict[str, Any]:
        descriptions = [row for row in values if row.get("redacted_text")]
        return {"requests": len(values), "descriptions": len(descriptions), "description_share": round(len(descriptions) / len(values), 4) if values else None, "mean_information_score": round(sum(float(row.get("information_score", 0)) for row in descriptions) / len(descriptions), 3) if descriptions else None, "mean_boilerplate_score": round(sum(float(row.get("boilerplate_score", 0)) for row in descriptions) / len(descriptions), 3) if descriptions else None}
    common = sorted(set(groups[agency_a]) & set(groups[agency_b]))
    return {"agencies": {agency_a: summarize([row for values in groups[agency_a].values() for row in values]), agency_b: summarize([row for values in groups[agency_b].values() for row in values])}, "shared_complaint_types": common, "by_complaint_type": [{"complaint_type": complaint, agency_a: summarize(groups[agency_a][complaint]), agency_b: summarize(groups[agency_b][complaint])} for complaint in common], "interpretation": "Descriptive comparison stratified by shared complaint types; differences do not establish agency performance or causal effects."}

@app.get("/api/v1/agencies")
def agencies() -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in records():
        key = r.get("agency") or "Unknown"; grouped.setdefault(key, []).append(r)
    return {"items": [{"agency": k, "records": len(v), "descriptions": sum(bool(r.get("redacted_text")) for r in v), "mean_information_score": round(sum(float(r.get("information_score", 0)) for r in v)/len(v), 3) if v else None} for k,v in sorted(grouped.items())]}

@app.get("/api/v1/resolutions/{unique_key}")
def resolution(unique_key: str) -> dict[str, Any]:
    row = next((r for r in records() if str(r.get("unique_key")) == unique_key), None)
    if row is None: raise HTTPException(status_code=404, detail="Resolution not found")
    safe = {k:v for k,v in row.items() if k not in {"resolution_description", "raw_text", "incident_address", "latitude", "longitude", "location"}}
    return safe
