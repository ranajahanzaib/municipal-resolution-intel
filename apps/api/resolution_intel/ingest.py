"""Resumable NYC Open Data (Socrata) ingestion using deterministic keyset paging."""
from __future__ import annotations
import json
import hashlib
import os
import re
import ssl
from datetime import date
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import logging
from .datasets import SocrataDatasetAdapter

LOGGER = logging.getLogger("resolution_intel.ingest")

class SocrataError(RuntimeError): pass


def _ssl_context() -> ssl.SSLContext | None:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None

def fetch(dataset: str = "erm2-nwe9", start: str | None = None, end: str | None = None, agency: str | None = None, limit: int = 1000, output: str = "data/bronze/nyc311.jsonl", app_token: str | None = None, adapter: SocrataDatasetAdapter | None = None) -> int:
    """Fetch bounded pages and checkpoint after each page in a JSONL snapshot."""
    source_adapter = adapter or SocrataDatasetAdapter.nyc_311(dataset)
    if source_adapter.dataset_id != dataset:
        raise ValueError("dataset argument must match the configured adapter resource ID")
    for label, value in (("start", start), ("end", end)):
        if value:
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value): raise ValueError
                date.fromisoformat(value)
            except ValueError as exc: raise ValueError(f"{label} must use YYYY-MM-DD") from exc
    if start and end and start >= end: raise ValueError("start must be earlier than exclusive end")
    if not 1 <= limit <= 50000: raise ValueError("limit must be between 1 and 50000")
    out = Path(output); out.parent.mkdir(parents=True, exist_ok=True)
    checkpoint = out.with_suffix(out.suffix + ".checkpoint.json")
    manifest_path = out.with_suffix(out.suffix + ".manifest.json")
    metadata_base = f"https://{source_adapter.domain}/api/views/{dataset}/columns.json"
    resource_base = f"https://{source_adapter.domain}/resource/{dataset}.json"
    metadata_request = urllib.request.Request(metadata_base, headers={"Accept": "application/json"})
    ssl_ctx = _ssl_context()
    open_kwargs: dict[str, Any] = {"context": ssl_ctx} if ssl_ctx is not None else {}
    try:
        with urllib.request.urlopen(metadata_request, timeout=30, **open_kwargs) as response: metadata = json.load(response)
        if not isinstance(metadata, list):
            raise SocrataError(f"Unexpected schema metadata response for {dataset}")
        available = {column.get("fieldName") for column in metadata if isinstance(column, dict) and column.get("fieldName")}
        selected_mapping = {canonical: source for canonical, source in source_adapter.fields.items() if source in available}
        selected = list(selected_mapping.values())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise SocrataError(f"Could not read dataset schema metadata for {dataset}: {exc}") from exc
    if "unique_key" not in selected_mapping:
        raise SocrataError(f"Dataset {dataset} does not expose required unique_key field")
    if (start or end) and "created_date" not in selected_mapping:
        raise SocrataError("Date-bounded ingestion requires the adapter to map created_date")
    if agency and "agency" not in selected_mapping:
        raise SocrataError("Agency filtering requires the adapter to map agency")
    if checkpoint.exists() and not out.exists():
        raise SocrataError(f"Checkpoint exists but snapshot is missing: {out}; remove the checkpoint to restart safely")
    query_identity = {"adapter": source_adapter.adapter_id, "domain": source_adapter.domain, "dataset": dataset, "start": start, "end": end, "agency": agency, "fields": selected_mapping}
    state = json.loads(checkpoint.read_text(encoding="utf-8")) if checkpoint.exists() else {"last_key": "", "count": 0, "query": query_identity, "byte_offset": 0}
    if checkpoint.exists() and "byte_offset" not in state:
        raise SocrataError("Checkpoint predates safe resume offsets; remove it and the snapshot to restart")
    if state.get("query") != query_identity:
        raise SocrataError(f"Checkpoint query does not match this request: {checkpoint}; remove it to start a new snapshot")
    if checkpoint.exists():
        checkpoint_offset = int(state["byte_offset"])
        if out.stat().st_size < checkpoint_offset:
            raise SocrataError("Snapshot is shorter than its checkpoint offset; restart with a fresh output path")
        with out.open("r+b") as snapshot:
            snapshot.truncate(checkpoint_offset)
    mode = "ab" if checkpoint.exists() else "wb"
    added = 0
    with out.open(mode) as stream:
        while True:
            key_field = selected_mapping["unique_key"]
            cursor_value = str(state["last_key"]).replace("'", "''")
            where = [f"{key_field} > '{cursor_value}'"] if cursor_value else []
            if start: where.append(f"{selected_mapping['created_date']} >= '{start}T00:00:00.000'")
            if end: where.append(f"{selected_mapping['created_date']} < '{end}T00:00:00.000'")
            if agency:
                agency_field = selected_mapping["agency"]
                where.append(f"{agency_field} = '{agency.replace(chr(39), chr(39)*2)}'")
            params = {"$select": ",".join(selected), "$order": f"{key_field} ASC", "$limit": str(limit)}
            if where: params["$where"] = " AND ".join(where)
            url = resource_base + "?" + urllib.parse.urlencode(params)
            request = urllib.request.Request(url, headers={"Accept": "application/json", **({"X-App-Token": app_token} if app_token else {})})
            rows = None
            for attempt in range(6):
                try:
                    with urllib.request.urlopen(request, timeout=60, **open_kwargs) as response: rows = json.load(response)
                    break
                except urllib.error.HTTPError as exc:
                    if exc.code not in (429, 500, 502, 503, 504) or attempt == 5: raise SocrataError(f"Socrata returned HTTP {exc.code}") from exc
                except (urllib.error.URLError, TimeoutError) as exc:
                    if attempt == 5: raise SocrataError(f"Socrata request failed: {exc}") from exc
                time.sleep(min(2 ** attempt, 30))
            if not rows: break
            keys = [str(row.get(key_field) or "") for row in rows]
            if not all(keys) or len(set(keys)) != len(keys) or keys != sorted(keys) or (state["last_key"] and keys[0] <= str(state["last_key"])):
                raise SocrataError("Socrata page did not advance in deterministic unique-key order")
            for source_row in rows:
                row = {canonical: source_row.get(source_field) for canonical, source_field in selected_mapping.items()}
                stream.write((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
            LOGGER.info("ingestion_page", extra={"dataset_id": dataset, "rows": len(rows), "cursor": rows[-1].get(key_field)})
            stream.flush(); os.fsync(stream.fileno())
            state["last_key"] = rows[-1].get(key_field, state["last_key"]); state["count"] += len(rows); added += len(rows)
            state["byte_offset"] = stream.tell()
            checkpoint_data = {**state, "query": query_identity, "updated_at": datetime.now(timezone.utc).isoformat()}
            checkpoint_tmp = checkpoint.with_suffix(checkpoint.suffix + ".tmp")
            with checkpoint_tmp.open("w", encoding="utf-8") as checkpoint_file:
                checkpoint_file.write(json.dumps(checkpoint_data))
                checkpoint_file.flush(); os.fsync(checkpoint_file.fileno())
            os.replace(checkpoint_tmp, checkpoint)
            if len(rows) < limit: break
    digest = hashlib.sha256()
    with out.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    manifest = {
        "dataset_id": dataset,
        "adapter_id": source_adapter.adapter_id,
        "source_url": resource_base,
        "queried_at": datetime.now(timezone.utc).isoformat(),
        "date_start_inclusive": start,
        "date_end_exclusive": end,
        "agency": agency,
        "fields_selected": selected_mapping,
        "rows_added_this_run": added,
        "rows_seen_total": state["count"],
        "snapshot_path": str(out),
        "sha256": digest.hexdigest(),
    }
    manifest_tmp = manifest_path.with_suffix(manifest_path.suffix + ".tmp")
    manifest_tmp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    os.replace(manifest_tmp, manifest_path)
    LOGGER.info("ingestion_complete", extra={"dataset_id": dataset, "adapter_id": source_adapter.adapter_id, "rows_added": added, "rows_seen_total": state["count"], "snapshot": str(out)})
    return added
