UV_CACHE_DIR ?= $(CURDIR)/.uv-cache
export UV_CACHE_DIR

.PHONY: setup ml-setup demo dev ingest pipeline embed cluster index test lint typecheck build docker-up docker-down benchmark
setup:
	uv sync --extra dev
	cd apps/web && pnpm install

ml-setup:
	uv sync --extra dev --extra ml

demo:
	$(MAKE) ingest START=$${START:-2025-01-01} END=$${END:-2025-02-01} LIMIT=$${LIMIT:-1000}
	$(MAKE) pipeline
	@echo 'Start the API and web app with `make dev`.'

dev:
	@echo 'API: PYTHONPATH=apps/api uv run uvicorn resolution_intel.api:app --reload'
	@echo 'Web: cd apps/web && pnpm dev'

ingest:
	PYTHONPATH=apps/api uv run python -m resolution_intel.cli ingest --start $${START:-2025-01-01} --end $${END:-2025-02-01} --limit $${LIMIT:-1000}

pipeline:
	PYTHONPATH=apps/api uv run python -m resolution_intel.cli pipeline

embed:
	@test -n "$(MODEL)" && test -n "$(REVISION)" || (echo 'Set MODEL and REVISION (immutable model commit)' && exit 2)
	PYTHONPATH=apps/api uv run --extra ml python -m resolution_intel.cli embed --model "$(MODEL)" --revision "$(REVISION)"

cluster:
	@test -n "$(EMBEDDING_DIR)" || (echo 'Set EMBEDDING_DIR to an embedding run directory' && exit 2)
	PYTHONPATH=apps/api uv run --extra ml python -m resolution_intel.cli cluster-project --embeddings "$(EMBEDDING_DIR)" $(if $(MAX_POINTS),--max-points $(MAX_POINTS),)

index:
	@test -n "$(EMBEDDING_DIR)" || (echo 'Set EMBEDDING_DIR to an embedding run directory' && exit 2)
	PYTHONPATH=apps/api uv run --extra ml python -m resolution_intel.cli index --embeddings "$(EMBEDDING_DIR)"

test:
	PYTHONPATH=apps/api uv run pytest

lint:
	uv run ruff check apps/api tests
	cd apps/web && pnpm lint

typecheck:
	uv run pyright apps/api
	cd apps/web && pnpm typecheck

build:
	cd apps/web && pnpm build

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

benchmark:
	PYTHONPATH=apps/api uv run python -m resolution_intel.cli pipeline --input data/bronze/nyc311.jsonl
