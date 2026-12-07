# CareerPath

A career-direction job recommender built as a modular Python application. The architecture and
requirements are in [JOB_RECOMMENDER_SPEC.md](JOB_RECOMMENDER_SPEC.md).

**Current scope:** Phase 0 foundation and fixture-backed Greenhouse and Lever ingestion.
The default demo reads two synthetic Greenhouse jobs into PostgreSQL and stores raw snapshots locally.
It does not generate recommendations yet. No live sources, inference, or cloud resources are enabled.

## Run locally

Prerequisites: Python **3.12.14**, **uv 0.12.10**, and Docker with Compose and a running daemon.
`uv` can install the pinned Python automatically if it is missing. Initial setup downloads packages
and container images; ingestion and tests make no requests to ATS or inference providers.

```sh
make bootstrap
make demo
make test
make test-integration
make local-down
```

`make demo` starts PostgreSQL, applies migrations, and ingests the fixture twice. On a fresh database,
the first run reports `new: 2`; the second reports `new: 0, unchanged: 2`. Final totals are two jobs,
two immutable content versions, and two source runs. Additional replays add run records only.

`make test` runs formatting, lint, strict source type checks, and unit tests without a database.
`make test-integration` requires the local database from `make local-up` and runs actual migrations
in a disposable schema per test. It drops only those generated schemas; it does not reset demo data.
Direct `pytest` skips integration tests unless `TEST_DATABASE_URL` is explicitly set.

PostgreSQL listens on **127.0.0.1:54329**. Its named volume survives `make local-down`.
Raw objects from the host CLI live under ignored `data/objects/`. No reset command runs implicitly.

## Commands and configuration

```sh
make local-up
make db-migrate
uv run --frozen career-recommender check-config
uv run --frozen career-recommender ingest --sources config/sources.example.yaml
make status
make docker-demo       # build and run the same CLI in a non-root container
```

To try the separate synthetic Lever board after `make db-migrate`:

```sh
uv run --frozen career-recommender ingest --sources config/sources.lever.example.yaml
```

Replay that command to verify no new jobs or content versions are created. Lever fixtures are raw
API-shaped arrays. Their configuration must declare `fixture_is_complete: true` to allow closure;
without that declaration, the fetch is partial and cannot close missing jobs. This fixture flag
does not implement or verify live API pagination.

Run commands from the repository root. Configuration is validated from environment variables and
versioned YAML. See [.env.example](.env.example), [pipeline.yaml](config/pipeline.yaml), and
[sources.example.yaml](config/sources.example.yaml). `.env.example` documents variables; the host CLI
does **not** automatically load `.env`. Export overrides in your shell. The default database password
is public, local development data only. Do not reuse it for a remote database.

The sample profile is synthetic and reserved for later phases; ingestion does not load a resume.
Keep private inputs under ignored `private/` or `data/` and local source/profile settings in
`config/sources.yaml` / `config/user_profile.yaml`. Never commit actual resumes, feedback, secrets,
or database exports. Live sources and production `APP_ENV` values are rejected by this slice.

Container execution uses a separate named raw-object volume; `file://` references are local to the
runtime that created them. Use the host workflow or container workflow consistently for one dataset.

## How it fits together

`CLI → JobSource → validated SourceJob records → ingestion service → PostgreSQL + ObjectStore`

- [Source contracts](src/career_recommender/domain/contracts.py) isolate providers from persistence.
- [Greenhouse fixture adapter](src/career_recommender/sources/greenhouse.py) reads bounded local JSON.
- [Lever fixture adapter](src/career_recommender/sources/lever.py) uses the same storage/lifecycle pipeline.
- Provider converters live in [Greenhouse](src/career_recommender/ingestion/greenhouse.py) and
  [Lever](src/career_recommender/ingestion/lever.py); each converts one posting into `SourceJob`.
- [Normalization helpers](src/career_recommender/ingestion/normalize.py) handle shared text/HTML/URL cleanup.
- [Ingestion](src/career_recommender/ingestion/service.py) serializes each board and reconciles snapshots.
- [Storage](src/career_recommender/storage/) separates canonical jobs, source lifecycle, and raw blobs.

Details and verification status: [architecture](docs/architecture.md),
[phase acceptance](docs/phase-status.md), and [local operations](docs/runbooks/local-development.md).

## Remaining work

Full Phase 1 still needs Ashby, manual import, conservative cross-source deduplication, verified
employer coverage, and hardened opt-in HTTP fetching. Real employer coverage is currently **zero**;
synthetic identifiers are never presented as verified boards. Features/ranking, API/dashboard,
feedback, training, and deployment belong to later phases. Cloud provisioning and paid usage require
owner approval. The [baseline CI run passed](https://github.com/choijin/career-path-recommender/actions/runs/47673027322)
for commit `ca496be`; the Lever increment still needs its own GitHub run after an approved push.
