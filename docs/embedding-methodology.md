# Embedding methodology

The `embed` stage uses Sentence Transformers on unique `embedding_text` values and stores unit-normalized vectors as Parquet parts. The model ID and immutable 40- or 64-character model commit are required. A SQLite catalog stores content hashes and request mappings; the embedding stage resumes from its last committed Parquet part. Each run records source SHA-256, model/revision, device, dimensionality, normalization, counts, artifact paths, and duration.

The implementation uses `encode_document` for corpus descriptions. Query-time vector retrieval uses `encode_query` against the same model revision. Sentence Transformers documents batched encoding, query/document methods, explicit device selection, normalization, and model revision configuration in its [model API](https://www.sbert.net/docs/package_reference/sentence_transformer/model.html).

The repository does not choose a default model. Before running, check the selected model's license, language coverage, intended use, and source revision. CPU execution is supported; the installed PyTorch build determines whether CUDA or Apple Silicon acceleration is available. Embeddings are model-derived similarities, not outcome labels.
