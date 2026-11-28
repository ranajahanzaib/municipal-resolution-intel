# Resolution Intelligence

**Understanding how cities respond.**

Resolution Intelligence is an open-source scientific research platform and observatory for analyzing the language municipal agencies use to describe service request handling (such as NYC 311). The central research question:

> **Can we distinguish informative municipal resolution descriptions from repetitive administrative boilerplate?**

The platform approaches closed service requests as administrative reports rather than independent proof of physical resolution. It combines metadata-driven Socrata ingestion, conservative multi-pattern PII redaction, heuristic information and boilerplate scoring, SimHash LSH near-duplicate template clustering, an analytical FastAPI backend, and an interactive Next.js research observatory.

---

## Showcase

![Municipal Resolution Observatory](docs/screenshots/overview.png)
_The Municipal Language Observatory displaying live-ingested NYC 311 service requests, template repetition frequencies, boilerplate-vs-information signal spectrums, and redacted resolution records with heuristic scoring._

---

## Visual Demonstration Gallery

### Language Patterns & Template Analysis

![Language Pattern Analysis](docs/screenshots/pattern-analysis.png)
_Language Signal Spectrum (independent boilerplate vs. information content) alongside exact normalized template frequencies (e.g. repeated police response templates)._

### Redacted Resolution Records & Information Content

![Observed Resolution Descriptions](docs/screenshots/resolutions-table.png)
_Analytical records table displaying request IDs, handling agencies, complaint types, redacted descriptions, and calculated information content meters._

### Observatory in Light Mode

![Observatory Light Mode](docs/screenshots/light-mode.png)
_Clean, high-contrast light theme with accessible typographic hierarchy and full analytical visualization._

### CLI Pipeline Execution

![CLI Execution Pipeline](docs/screenshots/cli-pipeline.svg)
_Deterministic, resumable data processing pipeline running normalization, scoring, exact template grouping, and SimHash near-duplicate template detection._

---

## Key Features

- **Resumable Open Data Ingestion**: Cursor-based keyset pagination with automatic Socrata metadata negotiation, bounded query ranges, SSL certificate validation, and resumable checkpoints.
- **Conservative Privacy Redaction**: Multi-pattern redaction rules strip phone numbers, dates, times, street addresses, reference IDs, and sensitive tokens while preserving action verbs and administrative cues.
- **Decoupled Language Signals**:
  - **Information Content Score**: Evaluates nine distinct semantic cues (reported action, observed condition, stated outcome, closure reason, next steps, responsible party, temporal details, case context, and limitations) without rewarding verbosity alone.
  - **Boilerplate Score**: Combines exact normalized reuse counts with administrative formulaic phrase cues.
- **Template Detection (Exact & Near-Duplicate)**:
  - Exact normalized template counts across millions of records.
  - Near-duplicate clustering powered by 32-bit SimHash locality-sensitive hashing (LSH) over character trigrams with exact character and token Jaccard verification.
- **Offline ML & Semantic Embeddings (Optional Extra)**:
  - Resumable embedding pipeline with Sentence Transformers and pinned model commits.
  - Seeded UMAP dimensionality reduction and HDBSCAN density clustering for outlier and anomaly detection.
  - Reciprocal-rank hybrid search with Qdrant vector indexing and lexical fallback.
- **Interactive Research UI**: Next.js 16 dashboard with responsive layouts, dark/light theme toggle, real-time dataset metrics, and CSV export.

---

## Architecture & Data Flow

```text
       NYC Open Data (Socrata API)
                    │
                    │ Keys-ordered SODA queries ($select, $where, $order)
                    ▼
     data/bronze/nyc311.jsonl (+ checkpoint)
                    │
                    │ Normalization, PII redaction, heuristic scoring
                    ▼
  data/silver/nyc311-analysis.jsonl (+ manifest)
                    │
         ┌──────────┴──────────┐
         ▼                     ▼
data/gold/templates/     data/gold/embeddings/ (optional ML)
(SimHash LSH groups)     (Parquet vectors, UMAP, HDBSCAN)
         │                     │
         └──────────┬──────────┘
                    │
                    ▼
        FastAPI Backend (:8000)
                    │  REST & Search Endpoints
                    ▼
     Next.js Web Observatory (:3000)
```

- **Bronze**: Raw ingested records from source Socrata datasets. Kept isolated from derived outputs; never exposed directly over APIs.
- **Silver**: Redacted, normalized, and scored JSONL records with cryptographic SHA-256 manifests.
- **Gold**: High-order analytical artifacts including exact/near templates, optional dense vector embeddings, UMAP coordinates, and HDBSCAN outlier metrics.

---

## Quick Start

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (fast Python package manager)
- Node.js 20+
- [pnpm](https://pnpm.io/) 9+

### 1. Installation

```bash
# Clone the repository
git clone https://github.com/ranajahanzaib/municipal-resolution-intel.git
cd municipal-resolution-intel

# Install Python and web dependencies
make setup
```

### 2. Environment Configuration

```bash
cp .env.example .env
```

Default local configuration:

```env
# Optional Socrata token for higher rate limits
SOCRATA_APP_TOKEN=

# API URL accessed by the web dashboard
NEXT_PUBLIC_API_URL=http://localhost:8000

# Allowed CORS origins
CORS_ORIGINS=http://localhost:3000

# Path to silver analysis dataset
RESOLUTION_DATA_PATH=data/silver/nyc311-analysis.jsonl
```

### 3. Ingest Real Data & Run Analysis Pipeline

Fetch a real snapshot of NYC 311 service requests and process it through the silver normalization pipeline:

```bash
# Ingest 1,000 records from NYC Open Data
make ingest START=2025-01-01 END=2025-02-01 LIMIT=1000

# Run normalization, PII redaction, and scoring pipeline
make pipeline

# (Optional) Detect near-duplicate templates via SimHash LSH
PYTHONPATH=apps/api uv run python -m resolution_intel.cli detect-templates
```

### 4. Start the Application

Start the backend and frontend services:

```bash
# Terminal 1: Start FastAPI Backend
PYTHONPATH=apps/api uv run uvicorn resolution_intel.api:app --reload --port 8000

# Terminal 2: Start Next.js Frontend
cd apps/web && pnpm dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

---

## CLI Reference

The unified CLI tool `resolution-intel` manages data pipelines and offline computation:

| Command                  | Description                                                    | Example                                                                          |
| :----------------------- | :------------------------------------------------------------- | :------------------------------------------------------------------------------- |
| `ingest`                 | Fetch date-bounded records from Socrata with keyset pagination | `resolution-intel ingest --start 2025-01-01 --end 2025-02-01 --limit 1000`       |
| `pipeline`               | Normalize, redact, score, and group exact templates            | `resolution-intel pipeline --input data/bronze/nyc311.jsonl`                     |
| `detect-templates`       | Cluster near-duplicate templates via SimHash LSH               | `resolution-intel detect-templates --char-threshold 0.82 --token-threshold 0.72` |
| `embed` _(ML)_           | Compute dense text embeddings with pinned model commit         | `resolution-intel embed --model BAAI/bge-small-en-v1.5 --revision <commit_hash>` |
| `cluster-project` _(ML)_ | Run UMAP projection and HDBSCAN clustering                     | `resolution-intel cluster-project --embeddings data/gold/embeddings/<run_id>`    |
| `index` _(ML)_           | Index embeddings into Qdrant vector database                   | `resolution-intel index --embeddings data/gold/embeddings/<run_id>`              |

---

## API Reference

The FastAPI service exposes analytical, search, and data quality endpoints:

### Exploration Endpoints

- `GET /health`: Service status and loaded artifact readiness.
- `GET /api/v1/overview`: Snapshot totals (records, descriptions, agencies, distinct templates, mean information score).
- `GET /api/v1/resolutions`: Paginated resolution records with agency filters, search query, and information score meters.
- `GET /api/v1/resolutions/{unique_key}`: Detailed single-record view (with raw coordinates and unredacted PII stripped).
- `GET /api/v1/templates`: Most frequent exact normalized resolution templates and repetition counts.
- `GET /api/v1/spectrum`: Boilerplate score vs. information score distribution for template text.
- `GET /api/v1/search?q={query}`: Hybrid search (combines Qdrant vector similarity with lexical term matching; degrades gracefully to lexical when vector index is offline).
- `GET /api/v1/export.csv`: Stream sanitized CSV export with formula injection protection (`=`/`+`/`-`/`@` escaping).

### Analytical & Quality Endpoints

- `GET /api/v1/filters`: Available categorical filters (agencies, complaint types, boroughs, date boundaries).
- `GET /api/v1/timeline`: Monthly aggregation of request volumes, description coverage, and average information content.
- `GET /api/v1/data-quality`: Ingestion integrity metrics (duplicate IDs, description coverage, redaction rates).
- `GET /api/v1/compare?agency_a={A}&agency_b={B}`: Stratified comparative analysis across shared complaint types.
- `GET /api/v1/agencies`: Per-agency volume, description coverage, and mean information score summaries.

Interactive OpenAPI documentation is available at `http://localhost:8000/docs`.

---

## Verification & Testing

The repository includes a comprehensive test suite covering normalization, scoring heuristics, Socrata ingestion, API routes, and near-duplicate template detection:

```bash
# Run full unit and integration test suite
make test

# Run linter (Ruff for Python, ESLint for Next.js)
make lint

# Run static type checking (Pyright for Python, TypeScript for Next.js)
make typecheck

# Verify Next.js production build
make build
```

---

## Scientific Integrity

1. **Closed ≠ Resolved**: A closed record indicates an administrative status transition, not independent empirical verification that the underlying issue was corrected.
2. **Descriptions are Reports**: Resolution text captures what an agency chose to document in its tracking system.
3. **Repetition ≠ Lack of Value**: Administrative boilerplate may accurately reflect standardized legal or operational procedures.
4. **Context Matters**: Cross-agency comparisons require controls for jurisdictional responsibility, complaint severity, and service complexity.
5. **Heuristic Scores are Not Ratings**: Information and boilerplate scores quantify specific textual patterns; they are exploratory screening instruments, not agency performance grades.

---

## License & Custom Work

[![Hire me](https://img.shields.io/badge/Open%20to%20work-work%40withrana.com-brightgreen)](mailto:work@withrana.com) [![LinkedIn](https://img.shields.io/badge/LinkedIn-workwithrana-0A66C2?style=flat&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/workwithrana)
[![Upwork](https://img.shields.io/badge/Upwork-Hire%20Me-14A800?style=flat&logo=upwork&logoColor=white)](https://www.upwork.com/freelancers/~01bbcf6edb91a8df5f)
[![Contra](https://img.shields.io/badge/Contra-Hire%20Me-000000?style=flat)](https://contra.com/ranajahanzaib/)

**License:** MIT, see [LICENSE](LICENSE). Free for personal, academic, and commercial use.

**Author:** Rana Jahanzaib

**Need this built for your stack?** Email me what you’re working on: work@withrana.com
