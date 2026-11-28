# Search methodology

The API performs lexical token-overlap ranking and, when model artifacts and Qdrant are available, dense query embedding with the same model ID/revision and cosine search. It combines the ranked lists with reciprocal rank fusion. `rank_fusion_score` and cosine similarity are ranking signals, not probabilities.

If model or Qdrant artifacts are unavailable, search returns an explicit `lexical_degraded` mode. The frontend displays that mode. The current lexical ranking is a simple token overlap baseline, not DuckDB FTS or BM25. Search results do not establish semantic equivalence or actual outcome equivalence.
