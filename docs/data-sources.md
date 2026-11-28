# Data sources

Primary source: NYC Open Data Socrata resource `erm2-nwe9`, 311 requests from 2020 onward. Historical resource: `76ig-c548`, 2010–2019. Source links and field notes are in [README](../README.md#data-source-and-scope).

The selected fields include request key and dates, agency, complaint type, status, resolution description, borough, community board, and channel where available. Queries exclude precise address, latitude, longitude, and location. The ingester reads Socrata column metadata at runtime and chooses available source fields from the adapter's supported mappings; source schemas and labels can change.

Ingestion uses ordered `unique_key` pagination with an exclusive cursor and writes each page before persisting the checkpoint. It retries transient HTTP/network failures with exponential delay. CSV and Parquet files are supported as local inputs to the normalization pipeline, not as Socrata bulk-download formats. The checkpoint resumes an interrupted traversal; it does not reconcile source records that are edited after download.
