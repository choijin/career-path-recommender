UV ?= uv
export UV_CACHE_DIR ?= $(CURDIR)/.cache/uv
export DATABASE_URL ?= postgresql+psycopg://career_local:career_local@localhost:54329/career_recommender

.PHONY: bootstrap local-up local-down db-migrate check test test-unit test-integration demo status image-build docker-demo

bootstrap:
	$(UV) sync --frozen
	$(UV) run --frozen career-recommender check-config

local-up:
	docker compose up -d --wait db

local-down:
	docker compose down

db-migrate:
	$(UV) run --frozen career-recommender db-migrate

check:
	$(UV) run --frozen ruff format --check .
	$(UV) run --frozen ruff check .
	$(UV) run --frozen mypy

test: check test-unit

test-unit:
	$(UV) run --frozen pytest tests/unit -q

test-integration: export TEST_DATABASE_URL = $(DATABASE_URL)
test-integration:
	$(UV) run --frozen pytest tests/integration -q

# Ingest twice: the second run should report unchanged jobs and no new versions.
demo: local-up
	$(MAKE) db-migrate
	$(UV) run --frozen career-recommender ingest
	$(UV) run --frozen career-recommender ingest
	$(UV) run --frozen career-recommender status

status:
	$(UV) run --frozen career-recommender status

image-build:
	docker build -f docker/batch.Dockerfile -t career-recommender:local .

docker-demo: local-up
	docker compose run --build --rm batch db-migrate
	docker compose run --rm batch ingest
	docker compose run --rm batch ingest
	docker compose run --rm batch status
