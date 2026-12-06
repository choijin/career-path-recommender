# Local development and operations

## Start, inspect, and stop

Run `make bootstrap`, then `make demo`. For separate steps use `make local-up`, `make db-migrate`,
`uv run --frozen career-recommender ingest`, and `make status`. `make local-down` stops the local
services and preserves volumes. Starting Docker Desktop is a prerequisite; the Makefile does not
launch or install system software.

If port 54329 is occupied, change the Compose loopback port and export the matching `DATABASE_URL`.
Configuration paths and fixture paths are relative to the repository root. No `.env` file is loaded
by the host CLI; export environment overrides. `uv`'s Makefile cache defaults to ignored `.cache/uv`.
`UV_CACHE_DIR` can override it if the home cache is unavailable.

`make docker-demo` builds the batch image, migrates the same database, and ingests twice with raw
storage in a named Docker volume. Prefer one execution mode for a dataset: host `file://` paths and
container `file://` paths are different namespaces. No web ports or API/UI services exist yet.

For Lever fixtures, use `uv run --frozen career-recommender ingest --sources
config/sources.lever.example.yaml` after migration. In a container, use
`docker compose run --build --rm batch ingest --sources config/sources.lever.example.yaml`.
Repeating ingestion adds run history without duplicating jobs/versions. A missing/false
`fixture_is_complete` declaration yields partial status and a nonzero CLI exit, protecting closure.

## Checks

`make test` needs no database, API keys, or live employer sources. `make test-integration` explicitly
sets `TEST_DATABASE_URL` from `DATABASE_URL` and tests migrations, pgvector, replay, versioning,
closure, partial/failure behavior, and rollback. It requires schema creation privileges on a local
development database. Each test drops only its own generated schema; use a disposable local DB,
never a production URL. Tests do not use `metadata.create_all` as a migration substitute.

The GitHub workflow repeats these checks with its own PostgreSQL service and builds a Linux/amd64
image. It does not deploy or publish images. Terraform and live-provider checks are deferred until
those components exist.

## Failure inspection

The CLI returns nonzero when any source is partial or failed. Structured `source_run_finished`
records report run IDs, counts, outcome, and duration without payload text or credentials. The
`source_runs` table is authoritative. Follow its raw URI to inspect the gzip snapshot; a failed
normalization retains rejected source records there. Manifests include fetch outcome and planned
counts, which do not prove that a database commit succeeded.

A failed/partial fetch must never close jobs. Verify `job_sources.missing_snapshots` and the most
recent complete snapshots when investigating closure. A process interrupted after recording
`started` needs investigation; there is no automatic abandoned-run recovery in this slice.
Connection loss can prevent recording a terminal outcome, while already committed data survives.

No live HTTP retries, external inference, automatic cloud upgrades, or schedules run here.
The software has no paid-provider keys or call path. Do not infer current job-market coverage from
fixture success.

## Data handling

Keep private input, exports, and raw objects in ignored directories. The current demo contains only
synthetic records. Preserve the database volume and its corresponding raw-object directory/volume
together if moving this local dataset. Backup/restore automation, retention, secret rotation, and
production incident procedures remain future deliverables; they are not claimed as verified here.
Do not delete Docker volumes as a routine troubleshooting step.
