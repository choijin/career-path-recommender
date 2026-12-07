# Phase acceptance

Initial verification: 2026-12-05. Lever increment: 2026-12-06. Local and remote results are
distinguished below; the original Greenhouse demo counts describe its initial run.

## Phase 0

**Complete for the local foundation.** All Phase 0 criteria below were verified locally.

| Criterion | Status and evidence |
| --- | --- |
| Reproducible local scaffold | Python 3.12.14, `uv.lock`, frozen bootstrap, modular `src/` layout |
| Validated configuration | Environment and versioned pipeline/source YAML; live source configuration rejected |
| PostgreSQL and pgvector | Actual initial Alembic migration applied to local PostgreSQL; integration verifies extension and schema |
| Secret-free automated checks | Ruff formatting/lint, strict source mypy, offline unit tests; PostgreSQL integration suite |
| Synthetic profile only | Labeled example profile and fixtures; private/config/raw/export paths ignored |
| Docker workflow | Persistent local DB and non-root batch image; verification results recorded below |

Prerequisites discovered: uv, Python, and Docker were installed. Docker Desktop was initially
stopped and was started for local verification. Package downloads required network access; no API
credentials, employer accounts, paid inference, or cloud resources were required. The uv container
registry denied access during the first build, so the build installs the same pinned uv from PyPI.

## Minimal Phase 1 slice

**Complete for the explicitly requested Greenhouse slice.** The full Phase 1 remains partial.

| Criterion | Implementation and verification |
| --- | --- |
| Fixture-backed Greenhouse | Explicitly synthetic board, bounded local reads, validated envelope and records |
| Normalization | Readable plain text, normalized URLs/whitespace, UTC source update date, unknown publication date |
| Stable keys and replay | Unique source keys; stable UUIDs/first-seen time; unchanged content reuses job versions and raw blobs |
| Changed content | Immutable normalized version added only for changed canonical content |
| Safe lifecycle | Two complete successful misses close; partial/failed/malformed snapshots never advance misses; reopening resets counter |
| Raw audit trail | SHA256-addressed deterministic gzip, per-run manifest, source config version, preserved original payload |
| Atomic updates and logs | Serialized board processing; transactional job/lifecycle/version/run changes; rollback tests and JSON run counts |

**Full Phase 1 is incomplete by design.** Remaining: Ashby adapter, manual import,
verified live employer boards and target coverage report, approved HTTP behavior with timeouts,
retries/host validation/response limits, conservative cross-source deduplication, broader source
metrics and alerting. No real employer coverage has been claimed.

## Initial baseline check results

- Clean project copy with no virtual environment: frozen bootstrap and configuration check passed;
  all 57 unit tests passed there as well.
- `make test`: formatting, Ruff lint, strict source mypy, and **57 unit tests passed**.
- `make test-integration`: **15 PostgreSQL tests passed**, including actual migrations,
  pgvector operations, model/migration consistency, lifecycle rules, and rollback.
- `make demo`: first ingestion added two jobs; replay added none. Verified totals:
  **2 jobs, 2 content versions, 2 source runs**.
- `make docker-demo`: the non-root batch container migrated and replayed successfully against
  the same synthetic database. Jobs/versions remained at **2/2**, with four total run records.
- Native Apple Silicon image build passed. Python and pgvector image digests are pinned.
- Workflow YAML and documentation links validated; `git diff --check` passed.

The database and raw storage remain local. No cloud resources were provisioned, no live source
adapter was enabled, and no paid inference was used. The initial test-isolation check exposed a
PostgreSQL search-path fallback to the public Alembic revision; the fixture now hides `public`
during migration and asserts its own tables exist. Only synthetic rows created during that check
were removed before the clean demo.

## Phase 1 Lever increment — 2026-12-06

**Complete for fixture-backed Lever ingestion.** Two of the three planned ATS adapters now work
offline. No live board coverage has been added; full Phase 1 remains incomplete.

- Provider selection supports Greenhouse, Lever, and mixed-board CLI runs.
- Lever descriptions preserve plain text and list sections; locations and source provenance are
  retained, while publication/update dates stay unknown.
- Fixture completeness must be declared explicitly; partial, malformed, duplicate, and failed
  captures cannot advance missing counters. Two complete misses close jobs; reappearance reopens.
- Replays preserve IDs, first-seen dates, job versions, and raw blob references. Changed content
  creates the expected new version.
- `make test`: formatting, Ruff, strict source mypy, and **86 unit tests passed**.
- `make local-up test-integration`: **20 PostgreSQL integration tests passed**, including Lever
  replay, change/closure/reopening, and mixed-provider CLI checks in disposable schemas.
- Native non-root batch image built successfully. Packaged Lever config loaded; container ingestion
  reported `new: 2`, followed by `new: 0, unchanged: 2` on replay.
- No dependencies, database migrations, paid services, or live HTTP fetching were added.

The [first GitHub Actions run](https://github.com/choijin/career-path-recommender/actions/runs/47673027322)
completed successfully for baseline commit `ca496be`, including its Linux/amd64 image build.
The Lever increment has been verified locally; its remote checks await an approved push.

Remaining Phase 1 work: Ashby, manual import, conservative cross-source deduplication, verified
employer coverage, hardened live fetching with actual pagination/completeness checks, and broader
source metrics/alerting. Fixture-only scope and the trusted completeness declaration are documented
in [ADR 0002](adr/0002-lever-fixture-completeness.md).

## Normalization layout cleanup — 2026-12-06

Greenhouse and Lever now use matching `ingestion/<provider>.py` converter files. The shared
`normalize.py` contains text/HTML/URL helpers; Lever's plain-text helper is shared for future
providers. Behavior and normalization versions are unchanged. All 86 unit and 20 PostgreSQL
integration tests passed, together with formatting, lint, and strict source typing.

## Later prerequisites

Live acquisition requires official interface/terms verification and real employer board IDs.
Jev requires account/access/response/retention/billing verification and explicit activation;
embeddings require a checked license and pinned model revision. Cloud deployment needs an approved
GCP project, billing, region, hosted PostgreSQL, owner authentication, CI identity, and secrets.
These do not block the offline slice. No later phase has begun.
