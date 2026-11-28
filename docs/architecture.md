# Architecture

The monorepo separates data acquisition, analysis, and serving. `resolution_intel.cli` runs ingestion and offline analytical stages. FastAPI reads silver and gold artifacts; HTTP requests do not fit clusters or projections. The Next.js browser client consumes read-only APIs.

Bronze stores the source snapshot, checkpoint, and provenance manifest. Silver stores redacted normalized records and a content-hash stage manifest. Gold stores unique-text embedding parts, request mappings, and versioned projection, cluster, topic, and index artifacts. The API verifies that projection artifacts match the current silver snapshot before exposing atlas coordinates. Qdrant is optional; lexical search remains available if semantic artifacts or Qdrant are offline.

DuckDB-backed serving and scalable partitioned ingestion/analysis remain open work. The current JSONL analysis and API load records in memory and are appropriate for bounded extracts rather than the complete NYC collection. Do not commit datasets, model weights, or vectors.
