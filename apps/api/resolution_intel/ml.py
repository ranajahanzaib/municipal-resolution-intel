"""Offline model stages for unique normalized resolution texts.

All outputs are versioned artifacts. No coordinates or clusters are synthesized when a stage
has not run. Model execution requires explicit model ID and immutable model revision.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


def _load_arrow() -> tuple[Any, Any]:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Embedding artifacts require PyArrow; install project dependencies with uv") from exc
    return pa, pq


def _build_text_catalog(source: Path, database: Path) -> tuple[int, int]:
    connection = sqlite3.connect(database)
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE IF NOT EXISTS texts (text_id TEXT PRIMARY KEY, text TEXT NOT NULL)")
        connection.execute("CREATE TABLE IF NOT EXISTS requests (request_id TEXT PRIMARY KEY, text_id TEXT NOT NULL, agency TEXT, complaint_type TEXT, created_date TEXT)")
        connection.execute("DELETE FROM texts")
        connection.execute("DELETE FROM requests")
        batch: list[tuple[Any, ...]] = []
        with source.open(encoding="utf-8") as rows:
            for line_number, line in enumerate(rows, start=1):
                row = json.loads(line)
                text = str(row.get("embedding_text") or row.get("normalized_text") or "").strip()
                if not text:
                    continue
                text_id = hashlib.sha256(text.encode("utf-8")).hexdigest()
                request_id = str(row.get("unique_key") or f"row-{line_number}")
                batch.append((text_id, text, request_id, row.get("agency"), row.get("complaint_type"), row.get("created_date")))
                if len(batch) >= 5000:
                    _insert_catalog_batch(connection, batch)
                    batch.clear()
        if batch:
            _insert_catalog_batch(connection, batch)
        connection.commit()
        unique_count = connection.execute("SELECT COUNT(*) FROM texts").fetchone()[0]
        request_count = connection.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        return int(unique_count), int(request_count)
    finally:
        connection.close()


def _insert_catalog_batch(connection: sqlite3.Connection, batch: list[tuple[Any, ...]]) -> None:
    connection.executemany("INSERT OR IGNORE INTO texts(text_id, text) VALUES (?, ?)", ((row[0], row[1]) for row in batch))
    connection.executemany(
        "INSERT OR REPLACE INTO requests(request_id, text_id, agency, complaint_type, created_date) VALUES (?, ?, ?, ?, ?)",
        ((row[2], row[0], row[3], row[4], row[5]) for row in batch),
    )


def embed_texts(
    source_path: str,
    output_dir: str,
    model_id: str,
    revision: str,
    batch_size: int = 128,
    device: str | None = None,
) -> dict[str, Any]:
    """Embed unique texts in resumable Parquet parts; requires a pinned model commit."""
    import re

    if not re.fullmatch(r"[0-9a-fA-F]{40,64}", revision):
        raise ValueError("revision must be an immutable 40- or 64-character model commit ID")
    if not model_id.strip():
        raise ValueError("model_id must not be empty")
    if batch_size < 1 or batch_size > 4096:
        raise ValueError("batch_size must be between 1 and 4096")
    source = Path(source_path)
    if not source.is_file():
        raise FileNotFoundError(source)
    source_hash = sha256_file(source)
    config = {"source_sha256": source_hash, "model_id": model_id, "model_revision": revision, "batch_size": batch_size, "device": device or "auto", "normalization": "unit_length"}
    run_id = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]
    run_dir = Path(output_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    database = run_dir / "catalog.sqlite3"
    parts_dir = run_dir / "embedding_parts"
    parts_dir.mkdir(exist_ok=True)
    manifest_path = run_dir / "manifest.json"
    checkpoint_path = run_dir / "checkpoint.json"

    started = time.monotonic()
    unique_count, request_count = _build_text_catalog(source, database)
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError("Embedding requires the optional ML dependencies; run `uv sync --extra ml`") from exc
    model = SentenceTransformer(model_id, revision=revision, device=device)
    dimension = int(model.get_sentence_embedding_dimension())
    config["embedding_dimension"] = dimension
    config["resolved_device"] = str(model.device)
    prior: dict[str, Any] = {}
    existing_parts = sorted(parts_dir.glob("part-*.parquet"))
    if checkpoint_path.exists():
        prior = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        for key, value in config.items():
            if prior.get(key) != value:
                raise RuntimeError(f"Embedding checkpoint config changed for {key}; use a new output directory")
        expected_parts = int(prior.get("part_index", 0))
        if len(existing_parts) != expected_parts:
            raise RuntimeError("Embedding checkpoint and Parquet part files disagree; preserve or remove the run directory before retrying")
    elif existing_parts:
        raise RuntimeError("Parquet parts exist without a checkpoint; preserve or remove the run directory before retrying")
    last_text_id = prior.get("last_text_id", "")
    part_index = int(prior.get("part_index", 0))
    pa, pq = _load_arrow()
    connection = sqlite3.connect(database)
    processed = int(prior.get("processed_unique_texts", 0))
    try:
        cursor = connection.execute("SELECT text_id, text FROM texts WHERE text_id > ? ORDER BY text_id", (last_text_id,))
        while True:
            rows = cursor.fetchmany(batch_size)
            if not rows:
                break
            ids = [row[0] for row in rows]
            texts = [row[1] for row in rows]
            vectors = model.encode_document(texts, batch_size=batch_size, show_progress_bar=False, convert_to_numpy=True, normalize_embeddings=True)
            if vectors.ndim != 2 or vectors.shape != (len(texts), dimension):
                raise RuntimeError(f"Model returned unexpected embedding shape: {vectors.shape}")
            table = pa.table({"text_id": ids, "embedding_text": texts, "embedding": vectors.tolist()})
            part_path = parts_dir / f"part-{part_index:06d}.parquet"
            pq.write_table(table, part_path, compression="zstd")
            processed += len(texts)
            last_text_id = ids[-1]
            part_index += 1
            _atomic_json(checkpoint_path, {**config, "last_text_id": last_text_id, "part_index": part_index, "processed_unique_texts": processed})
            print(f"embedded {processed:,}/{unique_count:,} unique descriptions", flush=True)
    finally:
        connection.close()

    pa, pq = _load_arrow()
    with sqlite3.connect(database) as connection:
        mapping_path = run_dir / "request_text_mapping.parquet"
        cursor = connection.execute("SELECT request_id, text_id, agency, complaint_type, created_date FROM requests ORDER BY request_id")
        writer = None
        while rows := cursor.fetchmany(10_000):
            table = pa.table({name: [row[i] for row in rows] for i, name in enumerate(("request_id", "text_id", "agency", "complaint_type", "created_date"))})
            if writer is None:
                writer = pq.ParquetWriter(mapping_path, table.schema, compression="zstd")
            writer.write_table(table)
        if writer:
            writer.close()
        elif not mapping_path.exists():
            pq.write_table(pa.table({"request_id": [], "text_id": [], "agency": [], "complaint_type": [], "created_date": []}), mapping_path)
    part_hashes = {path.name: sha256_file(path) for path in sorted(parts_dir.glob("part-*.parquet"))}
    mapping_path = run_dir / "request_text_mapping.parquet"
    manifest = {
        **config,
        "model_run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "unique_description_count": unique_count,
        "request_mapping_count": request_count,
        "embedded_unique_count": processed,
        "embedding_parts": part_index,
        "duration_seconds": round(time.monotonic() - started, 3),
        "artifact_sha256": {**part_hashes, "request_text_mapping.parquet": sha256_file(mapping_path)},
        "artifacts": {"embeddings": "embedding_parts/", "request_mapping": "request_text_mapping.parquet"},
        "methodology": "Sentence Transformers encode; unit-normalized float vectors; one vector per unique embedding_text.",
    }
    _atomic_json(manifest_path, manifest)
    return manifest


def project_and_cluster(
    embedding_dir: str,
    seed: int = 42,
    neighbors: int = 15,
    min_dist: float = 0.1,
    min_cluster_size: int = 15,
    metric: str = "cosine",
    max_points: int | None = None,
) -> dict[str, Any]:
    """Fit seeded UMAP and HDBSCAN on actual stored vectors and write Parquet outputs."""
    try:
        import hdbscan
        import numpy as np
        import umap
        import pyarrow as pa
        import pyarrow.parquet as pq
        import pyarrow.dataset as ds
        from sklearn.decomposition import PCA
    except ImportError as exc:
        raise RuntimeError("Projection and clustering require `uv sync --extra ml`") from exc
    root = Path(embedding_dir)
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"No embedding manifest found at {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if max_points is not None and max_points < 3:
        raise ValueError("max_points must be at least 3 when sampling")
    dataset = ds.dataset(root / "embedding_parts", format="parquet")
    rng = np.random.default_rng(seed)
    reservoir: list[tuple[str, str, list[float]]] = []
    seen = 0
    for batch in dataset.to_batches(columns=["text_id", "embedding_text", "embedding"], batch_size=1024):
        for row in batch.to_pylist():
            seen += 1
            item = (row["text_id"], row["embedding_text"], row["embedding"])
            if max_points is None or len(reservoir) < max_points:
                reservoir.append(item)
            else:
                slot = int(rng.integers(0, seen))
                if slot < max_points:
                    reservoir[slot] = item
    if max_points is not None:
        reservoir.sort(key=lambda item: item[0])
    ids = [row[0] for row in reservoir]
    texts = [row[1] for row in reservoir]
    vectors = np.asarray([row[2] for row in reservoir], dtype=np.float32)
    if vectors.ndim != 2 or vectors.shape[0] < 3:
        raise ValueError("At least three unique embedded descriptions are required")
    if neighbors < 2 or neighbors >= vectors.shape[0]:
        raise ValueError("neighbors must be >= 2 and less than the selected point count")
    if min_cluster_size < 2:
        raise ValueError("min_cluster_size must be at least 2")
    run_config = {"parent_model_run_id": manifest["model_run_id"], "seed": seed, "neighbors": neighbors, "min_dist": min_dist, "metric": metric, "min_cluster_size": min_cluster_size, "point_count": len(ids), "corpus_unique_count": seen, "sample_limit": max_points}
    run_id = hashlib.sha256(json.dumps(run_config, sort_keys=True).encode()).hexdigest()[:16]
    started = time.monotonic()
    reducer = umap.UMAP(n_components=2, n_neighbors=neighbors, min_dist=min_dist, metric=metric, random_state=seed, transform_seed=seed)
    coordinates = reducer.fit_transform(vectors)
    pca_coordinates = PCA(n_components=2, svd_solver="full").fit_transform(vectors)
    # Unit-normalized vectors make Euclidean distance monotonic with cosine distance.
    clusterer = hdbscan.HDBSCAN(min_cluster_size=min_cluster_size, metric="euclidean", prediction_data=True)
    labels = clusterer.fit_predict(vectors)
    strengths = getattr(clusterer, "probabilities_", np.zeros(len(ids)))
    outlier_scores = getattr(clusterer, "outlier_scores_", np.zeros(len(ids)))
    output = root / "analysis" / run_id
    output.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"text_id": ids, "x": coordinates[:, 0], "y": coordinates[:, 1]}), output / "projection_umap.parquet", compression="zstd")
    pq.write_table(pa.table({"text_id": ids, "x": pca_coordinates[:, 0], "y": pca_coordinates[:, 1]}), output / "projection_pca.parquet", compression="zstd")
    pq.write_table(pa.table({"text_id": ids, "cluster_id": labels.astype(np.int64), "membership_strength": strengths.astype(np.float32), "outlier_score": outlier_scores.astype(np.float32)}), output / "clusters.parquet", compression="zstd")
    topic_payload: dict[str, Any] = {"available": False, "reason": "BERTopic stage has not run"}
    try:
        from bertopic import BERTopic
        topic_umap = umap.UMAP(n_components=min(5, vectors.shape[0] - 2), n_neighbors=min(neighbors, vectors.shape[0] - 1), min_dist=min_dist, metric=metric, random_state=seed, transform_seed=seed)
        topic_clusterer = hdbscan.HDBSCAN(min_cluster_size=min_cluster_size, metric="euclidean", prediction_data=True)
        topic_model = BERTopic(umap_model=topic_umap, hdbscan_model=topic_clusterer, calculate_probabilities=False, verbose=False)
        topics, _ = topic_model.fit_transform(texts, vectors)
        info = topic_model.get_topic_info()
        topic_records = json.loads(info.to_json(orient="records"))
        representatives = topic_model.get_representative_docs() or {}
        topic_payload = {
            "available": True,
            "topic_count": len({int(value) for value in topics if int(value) >= 0}),
            "topics": topic_records,
            "representative_descriptions": {str(key): values for key, values in representatives.items()},
        }
        pq.write_table(pa.table({"text_id": ids, "topic_id": [int(value) for value in topics]}), output / "topics.parquet", compression="zstd")
        _atomic_json(output / "topics.json", topic_payload)
    except ImportError:
        pass
    analysis_manifest = {
        **run_config,
        "model_run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(time.monotonic() - started, 3),
        "cluster_count_excluding_noise": len(set(int(value) for value in labels if value >= 0)),
        "noise_count": int(np.sum(labels < 0)),
        "topic_model": "BERTopic" if topic_payload["available"] else None,
        "artifacts": {"projection_umap": "projection_umap.parquet", "projection_pca": "projection_pca.parquet", "clusters": "clusters.parquet", "topics": "topics.parquet" if topic_payload["available"] else None},
        "projection_caveat": "UMAP is for visualization; semantic similarity must use original embedding vectors.",
    }
    _atomic_json(output / "manifest.json", analysis_manifest)
    return analysis_manifest


def index_qdrant(embedding_dir: str, url: str = "http://localhost:6333", collection: str | None = None, batch_size: int = 256) -> dict[str, Any]:
    """Build a model-run-scoped Qdrant collection from persisted unique-text vectors."""
    try:
        import pyarrow.dataset as ds
        from qdrant_client import QdrantClient, models
        from uuid import UUID
    except ImportError as exc:
        raise RuntimeError("Qdrant indexing requires `uv sync --extra ml`") from exc
    root = Path(embedding_dir)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    name = collection or f"resolution_{manifest['model_run_id']}"
    client = QdrantClient(url=url, timeout=60)
    vector_size = int(manifest["embedding_dimension"])
    if not client.collection_exists(name):
        client.create_collection(collection_name=name, vectors_config=models.VectorParams(size=vector_size, distance=models.Distance.COSINE))
    dataset = ds.dataset(root / "embedding_parts", format="parquet")
    uploaded = 0
    mapping_db = sqlite3.connect(root / "catalog.sqlite3")
    try:
        for batch in dataset.to_batches(columns=["text_id", "embedding"], batch_size=batch_size):
            points = []
            batch_rows = batch.to_pylist()
            placeholders = ",".join("?" for _ in batch_rows)
            agencies_by_text: dict[str, list[str]] = {}
            if batch_rows:
                query = f"SELECT text_id, agency FROM requests WHERE text_id IN ({placeholders}) AND agency IS NOT NULL GROUP BY text_id, agency"
                for text_id, agency in mapping_db.execute(query, [row["text_id"] for row in batch_rows]):
                    agencies_by_text.setdefault(text_id, []).append(agency)
            for row in batch_rows:
                text_id = row["text_id"]
                point_id = str(UUID(text_id[:32]))
                points.append(models.PointStruct(id=point_id, vector=row["embedding"], payload={"text_id": text_id, "model_run_id": manifest["model_run_id"], "agencies": agencies_by_text.get(text_id, [])}))
            client.upsert(collection_name=name, points=points, wait=True)
            uploaded += len(points)
    finally:
        mapping_db.close()
    result = {"collection": name, "url": url, "model_run_id": manifest["model_run_id"], "point_count": uploaded, "vector_size": vector_size, "distance": "cosine", "indexed_at": datetime.now(timezone.utc).isoformat()}
    _atomic_json(root / "qdrant-index.json", result)
    return result
