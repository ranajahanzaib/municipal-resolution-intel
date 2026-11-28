# Clustering methodology

`cluster-project` fits seeded UMAP coordinates for visualization and HDBSCAN on the original unit-normalized embedding vectors (Euclidean distance, monotonic with cosine distance for unit vectors). It also writes PCA baseline coordinates, cluster membership strengths, outlier scores, and run metadata. Optional BERTopic uses the same document texts and embeddings with seeded UMAP/HDBSCAN components and local class-based TF-IDF representations. Noise remains cluster `-1`.

Large runs can use deterministic reservoir sampling with `--max-points`; sampled projection/clustering outputs describe that selected population, not the full dataset. Cluster assignments are approximate. Run metadata records algorithm parameters and seed. Cluster stability, coherence, and external validity have not been evaluated. Clusters are not official categories, and UMAP distances do not preserve all distances in the original embedding space.
