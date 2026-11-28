FROM python:slim
WORKDIR /workspace
COPY pyproject.toml README.md ./
COPY apps/api ./apps/api
RUN pip install --no-cache-dir uv && uv sync --no-dev --no-editable
ENV PATH="/workspace/.venv/bin:$PATH" RESOLUTION_DATA_PATH=/workspace/data/silver/nyc311-analysis.jsonl QDRANT_URL=http://qdrant:6333 RESOLUTION_EMBEDDING_DIR=/workspace/data/gold/embeddings
EXPOSE 8000
CMD ["uvicorn", "resolution_intel.api:app", "--host", "0.0.0.0", "--port", "8000"]
