# Local architecture

The [project specification](../JOB_RECOMMENDER_SPEC.md) remains authoritative. This first increment
uses its modular monolith design and implements only ingestion infrastructure.

```mermaid
flowchart LR
    CLI[Operator CLI] --> Config[Validated environment and YAML]
    Config --> Source[Fixture Greenhouse adapter]
    Source --> Records[Normalized records and provenance]
    Records --> Ingest[Transactional ingestion]
    Source --> Raw[Content-addressed compressed local objects]
    Ingest --> DB[(PostgreSQL with pgvector)]
    Ingest --> Manifest[Per-run fetch manifest]
```

## Contracts and boundaries

`JobSource.fetch_board(SourceConfig)` returns a validated `FetchResult`: records, raw bytes,
timestamp, completeness, outcome, and validation counts. The adapter does not write the database.
The ingestion service writes raw bytes through `ObjectStore` before applying records. The
`LocalObjectStore` uses SHA256 of the original bytes and deterministic gzip; manifests are atomic
JSON writes. A later GCS implementation can replace this interface without changing normalization.

The schema implements only the tables required now: `sources`, `source_runs`, `jobs`, `job_sources`,
and `job_versions`. Source identity is `(provider, board_id, external_job_id)` through the source
foreign key. Canonical job IDs are UUIDs. Two postings with identical titles remain separate.
Cross-source deduplication is deferred; the source-link schema supports implementing it later.

Source records preserve original fields in compressed raw data. Immutable database versions contain
normalized fields, extraction provenance, and a raw object reference. Hashes exclude update timestamps
and provenance metadata, so timestamp-only updates do not request future enrichment. Changed
canonical content creates a version; reverting to previously seen content reuses its version.
No feature generation is implemented in this phase.

All database timestamps use time zones and UTC connections. Greenhouse `updated_at` is stored as
`source_updated_at`; `published_at` stays unknown. First-seen time is an observation, not publication.
Salary, employment type, seniority, skills, and other Phase 2 fields are deliberately unimplemented;
they must be introduced with explicit unknown states and provenance rather than inferred defaults.

## Transactions and lifecycle

A session advisory lock on a dedicated PostgreSQL connection serializes each board across fetch and
reconciliation. A run is committed as `started` before fetching. Raw storage precedes the database
transaction; job updates, source availability, versions, counters, and final run status commit
together. Failed application rolls back job changes and attempts to record a failed run separately.
If the database is unavailable, this final failure write can also fail; a durable `started` run then
requires operator investigation. Process death also leaves `started`; automatic recovery is deferred.

Only successful, complete snapshots can increment missing counters. Closure requires two such
misses by default, with a minimum of two configurable. Failed and partial snapshots never advance
missing counters. Seen jobs reset their counter, including in partial snapshots; closed jobs reopen
when seen again. A canonical job closes only when no source link remains active. Malformed and
duplicate records force partial status and remain inspectable in raw storage; there is no separate
quarantine table or retry queue yet.

PostgreSQL and the local filesystem cannot share one transaction. The raw object and fetch manifest
may survive a database rollback. Manifests describe `fetch_status` and `planned_counts` only;
`source_runs` is the authority for committed status. Harmless orphan artifacts are retained for
inspection. Automatic retention/garbage collection is deferred to a later phase.

## Reproducibility and portability

Python is pinned to 3.12.14; uv is pinned in CI/container builds, and `uv.lock` pins application and
test packages with hashes. Python and pgvector container images are pinned by digest.
PostgreSQL/pgvector is local Docker infrastructure. Versioned Alembic
migrations enable `vector` without introducing unused embeddings or Python vector packages.
Application code uses PostgreSQL rather than a SQLite approximation in integration tests.

The batch image runs as an unprivileged user and contains no development tooling in its final stage.
Compose persists database and raw artifacts in named volumes. The CI builds Linux/amd64; native
local builds support Apple Silicon. API/UI images, Terraform, GCS, hosted databases, semantic
providers, embedding downloads, MLflow, and training dependencies arrive only when their phases need
them. No cloud state or live account configuration is required now.

## Scope clarifications

There is no blocking architectural contradiction for this slice. Section 14's full Phase 1 table
requires three adapters and manual import; its explicit first task requests only Greenhouse. This
increment follows that narrower task and reports Phase 1 as partial. The canonical JSON's single
source fields are illustrative: durable source identity and availability live in `job_sources`.
See [ADR 0001](adr/0001-local-ingestion-slice.md).

The fixture shape follows the [official Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html),
including `id`, encoded HTML `content`, `updated_at`, and `meta.total`. Vendor documentation was
reviewed on 2026-12-05; this is not authorization or terms approval for real employer boards.
Future live fetching must verify the vendor interface, terms, employer identifiers, retry behavior,
host restrictions, redirects, and resource bounds before it is enabled.

## Provider conversion layout

Each provider has a reader in `sources/<provider>.py` and a converter in
`ingestion/<provider>.py`. Readers handle board snapshots and call converters for individual jobs.
Converters build the common `SourceJob` contract. `ingestion/normalize.py` contains shared text,
HTML, and URL helpers only; `ingestion/service.py` handles persistence and lifecycle decisions.

The original Greenhouse converter was moved out of the shared helpers to match Lever's layout.
The converters remain simple functions, with shared helper functions instead of an inheritance
hierarchy. Snapshot parsing and completeness rules remain explicit in each source adapter.

## Lever increment

The CLI now chooses Greenhouse or Lever per source configuration, allowing mixed fixture boards
through the same ingestion and storage contracts. Shared fixture helpers bound raw reads and
reject duplicate JSON fields. No schema change or additional dependency was needed.

Lever normalization assembles description, list headings/content, and closing text. Plain-text
API fields are preferred without interpreting them as HTML; HTML fallback is sanitized. Known
locations are normalized; unavailable dates remain unknown. Other structured fields stay in raw
storage for Phase 2 rather than being inferred during ingestion.

Lever arrays provide no completeness evidence. Offline captures require `fixture_is_complete`
in source config; false or missing declarations produce partial results. The flag is stored in
manifests, while PostgreSQL still owns committed run status. See
[ADR 0002](adr/0002-lever-fixture-completeness.md). No live pagination or employer coverage is claimed.
