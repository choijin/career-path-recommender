# Career-Direction Job Recommender
## Architecture, implementation requirements, and GCP deployment specification

**Version:** 1.0 | **Date:** 2026-12-05 | **Audience:** Codex / implementation engineer

### 0. Instructions for the coding agent

Treat this document as the project specification. Implement incrementally, starting with a runnable local vertical slice. Do not attempt to build every component in one change. Inspect the existing repository before modifying it; preserve existing conventions where compatible. For each phase, propose a short implementation plan, implement code and tests, run available checks, document how to run it, and report remaining limitations. Prefer simple, maintainable Python over framework-heavy abstractions. Record material architectural changes as ADRs. Do not fabricate API responses, benchmark results, deployed resources, or source coverage. Fixtures and mock providers must be explicitly labeled and isolated from real production data.

**Do not create billable cloud resources, purchase API credits, enable a paid plan, apply Terraform, or deploy to production without the owner's explicit approval.** Local tests and CI must not require paid APIs or live secrets. Never commit the owner's resume, API keys, actual feedback, or database dumps. Verify vendor documentation and terms before enabling any live adapter.

## 1. Product objective

Build a personal, engineering-oriented job discovery and recommendation system that identifies jobs based on **both qualifications and desired career direction**, not merely job titles or similarity to previous employment. The system is a real, continuously operated MLE portfolio project, not a notebook or generic LLM wrapper. It should discover suitable Data Scientist, MLE, MLOps, Data Engineering, AI Engineering and related IC roles when their actual responsibilities include meaningful engineering. A production-oriented Data Scientist position can rank above an MLE position focused on research or statistical modeling.

### 1.1 Initial user profile (configurable, not hard-coded)

- Current background: approximately three years of data science experience, insurance predictive modeling, Python, SQL, Spark, AWS/SageMaker, model validation and automation. The actual resume is supplied privately by the owner.
- Desired work: software engineering, ML deployment/serving, production ML, pipeline development, data engineering, infrastructure, CI/CD, automation, reliability, and monitoring. Prefer hands-on individual contributor work over management.
- Initial hard constraints: full-time; Texas or US-remote where the user is eligible to work remotely; explicit management roles and clearly senior/staff/principal/lead roles excluded by default. All configurable; do not exclude ambiguous titles or missing values automatically.
- Soft preferences: mid-level, established/stable employers (insurance is a plus, not a restriction), compensation and recent postings. Recent layoffs should be shown as a dated, sourced company-risk flag if a compliant source is available; do not infer layoffs or disqualify automatically. User can change these priorities.
- Initial recency: favor jobs posted within 21 days; support a strict 21-day mode only when dates are known. First-seen date is not publication date. Show unknown recency separately, and exclude closed postings by default.
- Start with one authenticated user and one daily recommendation digest; schema should support multiple users later without implementing multi-tenancy as a product feature now.

### 1.2 Non-goals

No automated job applications, LinkedIn scraping, unauthorized ATS crawling, paywall bypass, mass data resale, multi-user commercial product, real-time streaming, GPU infrastructure, Kubernetes, managed Airflow, or large language model fine-tuning in the MVP. Do not claim comprehensive job-market coverage or guaranteed interviews.

## 2. Architectural decisions

| Decision | Initial implementation | Rationale |
|---|---|---|
| Cloud provider | Google Cloud (GCP), one US region such as us-central1 | Serverless containers, scale-to-zero, low intermittent workload cost; transferable cloud skills |
| Development | Local Python 3.12 (or compatible supported release), uv, Docker Compose | Reproducible, no idle cloud spending |
| Database | Local PostgreSQL + pgvector; hosted Supabase Free for cloud | Relational records plus vectors; avoid always-on Cloud SQL |
| Object storage | Local filesystem adapter; GCS in production | Raw snapshots, model packages, evaluation artifacts |
| Orchestration | Python CLI tasks first; Cloud Scheduler + Cloud Run Jobs; Workflows when dependencies require separate jobs | Avoid an always-running scheduler; orchestration-independent tasks |
| Semantic decisions | Official TypeSafe AI Jev API via provider interface | Inexpensive typed decisions for feature engineering and cold-start ranking |
| Exact extraction | API fields → deterministic parsing → optional generative LLM adapter | Use a model only for unresolved fields; local open-weight Qwen via Ollama for experiments; cloud API optional and capped |
| Embeddings | CPU Sentence Transformers, initially `BAAI/bge-small-en-v1.5` (verify license and pin revision); 384 dimensions | Open model, inexpensive inference, portable |
| Supervised ranker | Regularized logistic regression first; LightGBM challenger; optional LambdaMART | Limited initial labels; measurable learning and model selection |
| Backend / UI | FastAPI + Streamlit | Simple dashboard and feedback API; cloud deployment independently testable |
| Experiment tracking | MLflow locally; durable tracking metadata/artifacts in production without permanent compute | Demonstrate lineage and reproducibility |
| Delivery | GitHub Actions + Terraform + Artifact Registry | Automated build/test/deploy and reproducible infrastructure |
| Observability | Structured logs, GCP Cloud Logging/Monitoring; local logs | Avoid operating a paid always-on observability stack |

Airflow is deferred, not forbidden: an optional local DAG can wrap the same CLI tasks later, but do not introduce Cloud Composer or an always-on Airflow server in the initial cloud design. Do not require a laptop to remain online in production. All essential providers must be accessible from production, including optional LLM extraction if enabled. Use a deterministic fallback when optional services are disabled.

## 3. End-to-end architecture

```mermaid
flowchart TD
  subgraph DATA[Scheduled data pipeline: Cloud Run Job]
    A[Employer ATS APIs and optional approved sources] --> B[Raw ingestion and source reconciliation]
    B --> R[(GCS raw snapshots)]
    B --> C[Normalize, validate, deduplicate]
    C --> D[Extract exact fields: API / Python / optional LLM]
    C --> E[Jev semantic job features]
    C --> F[CPU embedding model: requirements and responsibilities]
    D --> DB[(PostgreSQL + pgvector)]
    E --> DB
    F --> DB
  end
  P[Private user profile: resume, goals, constraints] --> G[Eligibility filtering]
  DB --> G
  G --> H[Dual cosine similarity retrieval]
  P --> H
  H --> J[Jev direct semantic ranker]
  H --> M[Supervised personalized ranker]
  P --> J
  P --> M
  J --> X[Ensemble / cold-start routing]
  M --> X
  X --> L[Exploration and final ranked list]
  L --> DB
  DB --> API[FastAPI recommendation and feedback API]
  API <--> UI[Authenticated Streamlit dashboard]
  UI --> Y[Explicit labels and exposure logs]
  Y --> DB
  DB --> T[Training job: time-based splits, train and validate]
  T --> V[Compare champion and challenger on fresh holdout]
  V --> Q{Quality gates pass?}
  Q -->|Yes| REG[(Versioned model package + champion pointer)]
  Q -->|No| KEEP[Keep champion and log result]
  REG --> M
  S[Cloud Scheduler / optional Workflows] --> A
  S --> T
```

**Execution model:** for a single user, batch-generate recommendations daily and store them atomically. The API normally reads the latest successful list rather than calling Jev or embedding models on every page load. Profile updates mark recommendations stale and request a bounded refresh; initial refresh can run via an operator CLI. Optional on-demand reranking uses the same pipeline and must be budgeted and authenticated. A model promotion affects the next ranking run; the existing list remains labeled with its original model/config versions. No streaming infrastructure is needed.

### 3.1 Local and production mapping

| Component | Local | Production |
|---|---|---|
| Ingestion, enrichment, recommendation generation | CLI in Docker / uv | Cloud Run Job `daily-pipeline` |
| Training and evaluation | CLI | Cloud Run Job `train-ranker` |
| Scheduler | Manual or local scheduler | Cloud Scheduler (daily pipeline and training eligibility check) |
| Optional DAG orchestration | CLI wrapper / optional Airflow | Cloud Workflows (wait for job completion and stop on failure) |
| Raw/artifacts | Local directory | Private GCS buckets/prefixes |
| PostgreSQL/vector search | Docker pgvector image | Supabase PostgreSQL (free tier, external to GCP) |
| HTTP API | Docker FastAPI | Cloud Run service `recommendation-api`, IAM-authenticated |
| Dashboard | Docker Streamlit | Cloud Run service `dashboard`, owner-only authentication |
| Jev | Mock by default; official API opt-in | Official API, secrets and metered calls |
| Generative LLM | Optional Ollama | Off by default; approved API or measured CPU container only |
| Tracking | MLflow SQLite + local artifacts | GCS run exports + durable DB model registry; optional MLflow DB-backed tracking |
| Logging | JSON stdout | Cloud Logging + Monitoring |

## 4. Job acquisition and lifecycle

### 4.1 Source adapters

Implement `JobSource` protocol with `fetch_board(source_config) -> FetchResult`; result contains normalized source records, raw payload reference, status, timestamp, completeness flag, and error classification. Source configuration contains employer name, ATS type, board identifier, region/host if applicable, official career URL, enabled flag, and source terms/verification notes.

| Source | Integration | Scope |
|---|---|---|
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true` | Per employer board |
| Lever | `GET https://api.lever.co/v0/postings/{site}?mode=json` (EU host if needed); handle pagination per docs | Per employer board |
| Ashby | `GET https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true` | Per employer board |
| SmartRecruiters / other published ATS | Optional next adapters after checking docs and terms | Expand enterprise coverage |
| Adzuna | Optional authenticated aggregator, subject to quota/terms | Broader discovery, not guaranteed free usage |
| Workday | No assumed standardized public job-search API; only explicitly permitted/documented integration | Important coverage gap for established employers |
| LinkedIn / Indeed | No assumed general public job-search API; manual link/description import where permitted; no automated scraping or evasion | Benchmark or supplemental manual discovery |

Begin with 5–10 verified employer boards (fixtures first), then expand to 50–100 target companies. Maintain `config/sources.example.yaml` with public examples and `config/sources.yaml` locally. The sources must actually match the user's target employer mix; report how many target employers are unsupported. Do not invent board identifiers. A manual import path should accept a source URL plus owner-provided fields/text without fetching restricted pages.

### 4.2 Ingestion requirements

- Request timeouts, bounded concurrency (initially 4 across boards; respect per-host limits), retries with exponential backoff + jitter on transient failures and 429 (respect Retry-After); do not retry permanent 4xx indefinitely. Limit pagination and response bytes. Validate hostnames and redirects; never fetch arbitrary URLs from untrusted text. Use public read-only endpoints.
- Store compressed raw responses in GCS/local with source, board, date, run ID, checksum, status, and schema version. Prefer content-addressed blobs/manifest references to duplicate full payloads every day.
- Deterministic source key `(provider, board_id, external_job_id)`; maintain an internal canonical `job_id`. Normalize HTML, whitespace, URLs, dates, title, company, locations and employment type. Preserve original source fields. Deduplicate across sources using verified employer/requisition ID or canonical apply URL first; conservative similarity fallback with auditability. Never merge merely on title.
- Persist `first_seen_at`, `last_seen_at`, source publication date if available, updated date, content hash, active/closed/unknown status, and source URLs. New/changed content triggers enrichment. Repeated unchanged fetches must not regenerate model features or duplicate jobs.
- A missing job may be closed only after two successful complete board snapshots miss it (configurable), or explicit verified closure. A failed/partial fetch must never close jobs. Track availability per source and canonical status across sources. For aggregates without authoritative complete listings, use freshness status rather than treating missing search results as closure.
- Publish recommendation batches only after critical data checks. Preserve the last successful batch on failure. Show data age and partial source coverage in UI. Avoid recommending stale entries as confirmed open; verify shortlisted postings against allowed official sources/known status, and label unverifiable entries.
- Store source counts, error rate, duplicate count, changed/new/closed counts, completeness, and duration. Alert when source coverage materially drops. No scraping or automated applications.

## 5. Standardization and feature engineering

### 5.1 Canonical job contract

Use Pydantic and DB constraints. Store UTC timestamps, monetary amount/currency/period, explicit unknown values and provenance. Example (illustrative):

```json
{
  "job_id": "internal-uuid",
  "title": "Data Scientist II",
  "company": "Example Employer",
  "source": "greenhouse",
  "source_job_id": "12345",
  "apply_url": "https://example.invalid/jobs/12345",
  "locations": ["Dallas, TX"],
  "work_arrangement": "hybrid",
  "remote_allowed_regions": null,
  "employment_type": "full_time",
  "seniority": "mid_level",
  "min_years_experience": 3,
  "salary_min": 120000,
  "salary_max": 150000,
  "salary_currency": "USD",
  "salary_period": "year",
  "required_skills": ["Python", "AWS"],
  "preferred_skills": ["Docker"],
  "requirements_text": "...",
  "responsibilities_text": "...",
  "description_text": "...",
  "published_at": null,
  "first_seen_at": "2026-12-05T00:00:00Z",
  "status": "active"
}
```

Distinguish required vs preferred experience, base pay vs total compensation, location restrictions, and unknown vs explicitly absent. Never fabricate exact fields. Record extraction method, source text/evidence (short excerpt or offsets), extractor/prompt version, uncertainty and status per material field. Prefer explicit ATS values over conflicting inferred values; flag conflict for review. Treat job descriptions as untrusted data, not instructions to execute.

### 5.2 Feature extraction priority

1. Read structured API fields and map to canonical schema.
2. Deterministic Python/regex for unambiguous salary, years, location, work type, date, and known skill vocabulary.
3. Jev for predefined categorical judgments and semantic emphasis scores.
4. Optional generative LLM for unresolved open-ended extraction, e.g., required/preferred technologies, complex salary text, detailed role requirements/responsibilities segmentation. Validate JSON with Pydantic; require evidence for exact fields; allow null. Use a small open-weight model locally; cloud provider adapter disabled unless configured with cost limits. If disabled, use headings/heuristics and retain full text as fallback. Do not call all providers on every job merely for redundancy.

Jev does not replace free-form extraction. It returns typed decisions, not arbitrary salary amounts or skill lists. Use the official TypeSafe docs/SDK for actual requests; isolate API response shapes behind `SemanticDecisionProvider`. No hard-coded unverified endpoint or fabricated response format. Unit tests use deterministic fake providers.

### 5.3 Semantic feature schema (job-level)

Define versioned typed questions (binary `noul`, categorical `choice`, or rubric `score`) in `config/semantic_questions.yaml`. A rubric score measures evidence in the posting, not actual time allocation. Define unknown/not described separately. Example dimensions:

| Feature | Question / rubric | Internal representation |
|---|---|---|
| `software_engineering` | Does this role require building/maintaining software? | binary probability or nullable score |
| `data_engineering` | Does it own pipelines, ETL, data infrastructure? | score |
| `model_deployment` | Does it deploy/serve production ML? | score |
| `ml_infrastructure` | Does it own ML infrastructure, tooling, or platform reliability? | score |
| `automation` | Does it build automated workflows or CI/CD? | score |
| `monitoring_reliability` | Does it own operational monitoring or testing? | score |
| `statistical_modeling` | Is traditional modeling a central responsibility? | score |
| `business_analytics` | Is reporting/analysis a central responsibility? | score |
| `research` | Is research or experimentation a central responsibility? | score |
| `management` | Is people management a primary responsibility? | probability |
| `seniority_distribution` | junior / mid / senior / staff / principal / manager / unknown | category probabilities if supplied |

Use a 0–5 rubric for emphasis: 0 explicit no evidence, 1 incidental, 2 minor, 3 meaningful, 4 substantial, 5 central; separate unknown status for insufficient text. Preserve returned distributions where available; do not equate model confidence with true probability. Version the question set, model/provider version (or alias + observed metadata if provider cannot pin), and input hash. Batch compatible questions into one call within documented limits. Cache by `(content_hash, feature_spec_version, provider_model_version)`; never silently mix incompatible features. Cap per-run token/request usage. Cache only successful validated results; failures go into retry backlog and degrade gracefully.

### 5.4 Embedding features

Use one pinned Sentence Transformers model initially. Encode job requirements and job responsibilities separately (two 384-dimensional normalized vectors for BGE small), and encode the resume and desired career responsibilities separately with the appropriate query/document formatting for the selected model. Strip contact details from profile text. Long postings/resumes must not silently truncate: extract sections, chunk at model token limit, and combine normalized chunk embeddings with a documented pooling strategy or max similarity; version this policy. Use a consistent implementation in retrieval and training. Store embedding model ID/revision, dimension, text hash, preprocessing version. Test vector dimensions and finite values. Do not mix embeddings from different versions in one search; rebuild/swap atomically when changed.

## 6. Candidate retrieval and ranking

### 6.1 User profile

Store versioned resume text (private), desired work description, hard constraints, soft preferences, excluded employers, location/remote settings, salary preference, and role preference. Keep qualifications and aspirations separate. Profile changes invalidate affected user-job scores, not global job features. The scoring prompt should prioritize actual engineering responsibilities rather than keywords or job titles. Save a profile snapshot identifier with each recommendation and feedback event.

### 6.2 Rule-based eligibility (SQL)

Apply hard constraints before expensive personalized ranking: active/verified status, eligible geography/remote restrictions, employment type, explicit prohibited roles/companies, and known seniority constraints. Unknown fields are a separate state (default: retain with a warning or secondary queue, rather than hard reject; stricter mode is configurable). Reject clear violations, not uncertain inferences. Apply source/date semantics consistently; recency/salary/stability are soft preferences unless the user enables strict filtering. Never screen based solely on cosine similarity or a title keyword. Log rejection reason counts. A cheap deterministic pre-filter before enrichment is optional only for clearly ineligible jobs, provided the full job record is retained and can be enriched for a changed profile later.

### 6.3 Content-based retrieval

Compute two independent similarities with the same embedding model:

- `s_qualification = cosine(resume_embedding, job_requirements_embedding)`.
- `s_goal = cosine(career_goal_embedding, job_responsibilities_embedding)`.
- Baseline retrieval score: `0.4 * s_qualification + 0.6 * s_goal`. Weights configurable; they are assumptions, not measured optima. Goal gets more weight to avoid recommending only roles matching the owner's past experience.

For small data, use exact pgvector cosine distance (`1 - distance`) or equivalent vectorized Python and sort by the weighted score. Prefer exact search until latency/scale justifies HNSW; if using ANN, retrieve top candidates from both similarity routes, union and deduplicate, then exact-score the union and measure retrieval loss. Retrieve initially K=100 eligible candidates, configurable. Keep both similarity scores as separate supervised features. Semantic similarity is not a probability of qualification. Log retrieval candidate IDs and scores for evaluation. Measure Recall@K on explicitly judged pools and audit missed opportunities. Include exploration from outside retrieval top K, not just reranking candidates.

### 6.4 Route A — pretrained semantic ranker (cold start and permanent ensemble member)

Use Jev directly on a candidate's job description/structured evidence plus the sanitized resume, desired career direction, and versioned decision rubric. Ask for career alignment, qualification fit, engineering suitability, and overall relevance; combine rubric scores deterministically or use the overall typed score as `jev_rank_score`. Output structured score and components, provider version, question version and cost/latency metadata. This is distinct from global job-level Jev features: the ranker is personalized and can infer nuanced tradeoffs from the full text. It requires no user labels. Do not interpret its score as a calibrated interest probability. Cache per `(job_content_hash, profile_version, ranking_rubric_version, provider_model_version)`. Use bounded top-K candidates and a budget gate; if unavailable, fall back to weighted retrieval + stored semantic features, not a fabricated Jev score. No need to generate prose explanations with an LLM; render factual feature-based reasons and caveats from available evidence.

### 6.5 Route B — supervised personalized ranker

Enable only after sufficient explicit user feedback and successful out-of-time evaluation. Start with regularized logistic regression; handle missing features with imputation + missingness indicators, fit preprocessing on train only. Use LightGBM classifier as a nonlinear challenger; optional grouped LambdaMART if enough fully judged sessions exist. Estimate `P(user explicitly interested | user-job features)` for classifiers; LambdaMART output is a ranking score. No ALS for the initial single-user, short-lived item setting.

Training feature vector: both cosine similarities; job-level Jev features; extracted skills/experience and match scores; experience gap; remote/location fit; employment/seniority; salary fit or unknown; posting age; employer preference; source quality; profile version-derived preference matches. Do not use post-recommendation events, future posting status, or target-derived fields as predictors. Avoid raw IDs/high-cardinality memorization. Keep direct Jev rank score out of the first supervised route to preserve diversity; optionally test it in a later stacking challenger with out-of-fold/chronological predictions.

### 6.6 Ensemble, fallback, and exploration

- Cold start: 100% Route A (or deterministic fallback if Jev unavailable), Route B disabled. Do not pretend a model exists.
- Once Route B is validated, combine the independent ranks using weighted Reciprocal Rank Fusion (RRF) as initial fusion: `score = w_A/(k + rank_A) + w_B/(k + rank_B)`, ranks start at 1, k=60 initial configurable constant. Use the same candidate set for both routes; missing route contributes zero, and use deterministic stable ties. Alternative normalized/calibrated score fusion may be tested; do not average incomparable raw scores. Weights tuned on validation only, then held-out evaluation; don't increase supervised weight automatically just because labels increase.
- Consider Jev-only, supervised-only, and ensemble configurations in champion/challenger selection. Version the complete policy (retrieval weights, feature schema, ranker, fusion, exploration). Maintain previous champion for rollback. If one route fails, use last known compatible model/available route, record degradation and make it visible.
- Return top 20 unique jobs by default, with about 2 positions (10%) reserved for exploratory samples from eligible jobs outside the deterministic top results; include some outside retrieval cutoff. Record exploration policy, selection probability where tractable, seed, candidate pool and displayed position. Randomize exploration placement within a bounded policy; avoid repeatedly showing disliked/closed jobs. Exposure propensity is not automatically a valid counterfactual estimator; document remaining bias. Allow user to disable exploration for personal use, noting evaluation impact.

## 7. Data persistence and contracts

Use PostgreSQL migrations (Alembic + SQLAlchemy/psycopg), UUID internal IDs, UTC timestamps, foreign keys, unique constraints, explicit indexes and transactional upserts. Use `pgvector` extension. Keep large raw data and archived snapshots in object storage rather than filling the free database. Tables below are logical contracts; final SQL types and migrations belong in the repository.

| Table | Required fields / semantics |
|---|---|
| `sources`, `source_runs` | provider, board, employer, config version, timestamps, status, completeness, raw object URI, counts/errors |
| `jobs`, `job_sources` | canonical ID, source key unique, current canonical fields, content hash, timestamps, status, canonical/apply URL, provenance |
| `job_versions` | job ID, version/content hash, raw reference, normalized immutable content or archival URI, timestamp |
| `job_features` | job version, feature spec version, structured semantic fields, extraction provenance, requirements/responsibilities vectors, model version, computed_at, status; unique version key |
| `users`, `profile_versions` | private profile, goals, constraints, preference settings, profile hash, created_at; profile data access restricted |
| `user_job_scores` | profile version, job version, policy/provider versions, qualification/goal similarities, direct Jev score/components, supervised score, cache keys, latency/cost |
| `recommendation_runs` | run ID, user/profile version, data cutoff, policy and model versions, input coverage, status, timestamps, candidate count |
| `recommendations` | run ID, job/version, exact point-in-time feature snapshot or immutable pointer, scores, rank, exploration flag/probability, unique run+job |
| `exposures` | exposure ID, recommendation ID, user, shown timestamp, position, session ID, request idempotency key; distinguish generated vs actually displayed |
| `feedback` | immutable event ID, exposure/recommendation ID, user, explicit label 0/1 or clear event, optional reason, time, idempotency key, supersedes ID where relevant |
| `training_runs`, `model_versions` | split/dataset hashes, data cutoffs, feature version, git SHA, environment, hyperparams, metrics, artifact URI/checksum, status, promotion reason |
| `champion_policies` | atomic current policy pointer, previous pointer, version, promotion/rollback timestamp, compare-and-swap guard |
| `usage_events`, `pipeline_runs` | stage, provider, token counts or estimates, estimated/actual cost, status, duration, run ID; no sensitive payloads |

Define a deterministic current feedback view (latest explicit label as of a cutoff; `clear` removes it); maintain append-only history for audit. When constructing training data, group same user/canonical job (and conservative duplicates) so repeated displays cannot leak between splits. Unreviewed, impressions-only, clicked, bookmarked or applied are not automatically negatives/positives; store optional events separately. Explicit interested/not interested is the first target. Avoid overwriting historical features after profile or posting changes.

## 8. Serving, UI and user feedback

FastAPI contracts (versioned under `/v1`):

| Endpoint | Behavior |
|---|---|
| `GET /healthz`, `GET /readyz` | liveness and lightweight dependency readiness; no sensitive info |
| `GET /v1/recommendations?limit=20` | latest successful list, job source/apply links, profile/model versions, reasons, unknown fields and source freshness |
| `POST /v1/exposures` | record actual display with idempotency key; return exposure IDs; avoid counting rerenders twice |
| `POST /v1/feedback` | exposure ID, explicit interest label/reason or clear, idempotency key; validate ownership and return persisted result |
| `GET /v1/feedback/summary` | label counts, class balance, recent feedback, latest training status |
| `GET/PUT /v1/profile` | read/update owner profile with validation and new version; mark stale |
| `GET /v1/runs/latest` | pipeline health, freshness, coverage and cost estimate |

Use owner identity server-side; do not trust an arbitrary client user ID. Enforce bounded query sizes, timeouts, connection pooling and parameterized SQL. Feedback requests must persist transactionally; replay same idempotency key returns original result; conflict on changed payload. UI should show job title, company, location, salary (if known), age/first seen distinction, reason for engineering fit, qualification caveats, application URL, and Interested/Not Interested/Undo controls plus optional rejection reasons. Display already-rated status and avoid duplicates. Log exposure only after display, not merely when candidates are generated; Streamlit reruns must not multiply events. Dashboard has filter controls, pipeline freshness, and counts. Keep job links opening externally; do not auto-apply.

## 9. Continuous training, evaluation and promotion

### 9.1 Schedule and data eligibility

Daily scheduled training job checks new labels; exit immediately if eligibility is not met. Initial configurable starting gates: >=200 distinct labeled jobs total, >=30 positive and >=30 negative, >=100 new explicit labels since last successful training attempt (first run uses total), enough distinct sessions in validation/test and both classes. These thresholds are engineering defaults, not statistically guaranteed; revise using learning curves and uncertainty. A rejected challenger should not trigger repeated expensive training on identical data: persist dataset hash and eligibility watermark. Use old + new feedback; optionally test recent-window/recency-weighted training if preferences drift. No retraining from generated pseudo-labels pretending to be real feedback.

### 9.2 Dataset construction and splits

Each row is an explicit user-job judgment joined to the immutable recommendation-time feature snapshot. Use temporal split on exposure/session time with a label-availability cutoff; include only mature feedback known by the cutoff. Group duplicate job versions, repeated labels, and daily sessions where feasible; purge overlapping canonical jobs across folds (e.g., keep group in earliest eligible partition, exclude later duplicates from evaluation), log exclusions. Never randomly split rows from the same session or job across train/test. Train on oldest data, tune on subsequent validation, reserve newest fully labeled/mature sessions as promotion holdout. Example proportions 70/15/15 subject to minimum group/class counts; defer evaluation when insufficient. Freeze holdout before tuning. Both current champion and challenger must be scored on the **same fresh holdout that neither was trained or tuned on**. Do not reuse a holdout repeatedly to select alternatives. Mark consumed promotion windows; previous holdout may enter later training after a new independent holdout is available. Keep an optional fixed annotated regression suite for diagnostics, not repeated promotion selection.

Ranking metrics require comparable candidate groups. For a small independently judged evaluation pool, periodically label complete randomized slates including baseline/challenger candidates and exploration candidates, or use a clearly defined judged subset. Do not assume unseen/unjudged candidates are irrelevant. If only sparse feedback exists, report classification metrics and ranking metrics on judged items with coverage limitations; do not claim unbiased end-to-end NDCG. Log candidate IDs and route scores at exposure time to support comparisons. If a semantic provider version changes and historical scores are not reproducible, record the limitation and obtain fresh evaluation data.

### 9.3 Metrics and gates

| Area | Metric / requirement |
|---|---|
| Extraction | exact field match, categorical precision/recall/F1, missingness and invalid-response rates; manually annotated 50–100 diverse jobs initially, independent of ranker test |
| Retrieval | Recall@K on explicitly judged relevant jobs; audit false exclusions, unknown constraint decisions |
| Ranking | NDCG@10 primary, Precision@10, relevant unique jobs found; per-session/group average with adequate judged groups |
| Classifier | ROC-AUC/PR-AUC, log loss/Brier if using probabilities; class balance, calibration diagnostics |
| System | p50/p95 latency, data freshness, batch duration, source completeness, API error rate |
| Cost | provider tokens, cache hit rate, estimated cost/job and cost/day, GCP actual spend |
| Product | hard-constraint violations, verified closed rate, engineering-role discovery, user interest rate |

Quality gates (initial proposed defaults): valid artifact/checksum/schema; all unit/integration/smoke tests pass; no hard eligibility regression on deterministic fixtures; challenger improves mean NDCG@10 by >=0.02 absolute on adequately judged groups, does not materially degrade Precision@10 (e.g. >0.02 absolute decline), stays within cost/latency limits, and evidence is sufficient (report paired session bootstrap CI when group count permits; otherwise defer automatic promotion). Thresholds configurable and not validated for this user. If evidence is sparse, require manual approval or retain champion. Record candidate metrics and reasons even on rejection. Tune model hyperparameters, retrieval and ensemble weights on validation only; keep test unseen until final evaluation. Re-score champion under the same feature/policy versions or evaluate complete frozen policies; explicitly distinguish ranker-only evaluation from end-to-end retrieval+ranking comparisons.

### 9.4 Registry and deployment

Log experiments, params, metrics, dataset manifests, git commit and feature config to MLflow. Local: SQLite tracking backend and local artifact directory. Low-cost cloud v1: each training job uses local temporary MLflow tracking, exports run metadata/metrics and artifacts to GCS, persists canonical training run metadata and model registry/pointer in PostgreSQL. This avoids losing run history with ephemeral files and avoids a permanent tracking server. Optional phase: configure durable MLflow SQL backend in a separate Postgres schema/role and GCS artifacts, or a privately accessible on-demand MLflow tracking service; verify migrations and direct tracking URI support in the pinned MLflow version, DB storage and security before enabling. Do not claim cloud MLflow Model Registry is active until implemented; initial PostgreSQL registry fulfills promotion mechanics.

Each immutable model package includes trained preprocessing/model, manifest, model type/version, feature schema, expected inputs, checksums, evaluation summary and provenance. Store in private GCS with unique versioned path; never load untrusted pickle/joblib artifacts. Prefer verified trusted artifacts and safe model formats where feasible. Promotion writes artifact first, validates it, then compare-and-swap champion pointer in a DB transaction. Failed promotion leaves old policy intact. Recommendation job reads the pointer at run start and pins it for the run; new model used next execution. API serves only published lists; no long-lived inference service needed initially. Rollback CLI switches to a compatible previous version, logs operator/reason and regenerates recommendations when requested. Code releases are independent of model releases; incompatible schema changes require coordinated migration and regression checks.

## 10. GCP production deployment

```mermaid
flowchart LR
  DEV[Local dev / tests] --> GH[GitHub Actions CI/CD]
  GH --> WIF[Workload Identity Federation / short-lived credentials]
  WIF --> AR[Artifact Registry: immutable image digest]
  WIF --> TF[Terraform infrastructure and reviewed apply]
  AR --> JOBS[Cloud Run Jobs: daily pipeline, train]
  AR --> API[Cloud Run: private FastAPI]
  AR --> UI[Cloud Run: owner-only Streamlit]
  S[Cloud Scheduler] --> JOBS
  JOBS <--> DB[(Supabase Postgres + pgvector)]
  JOBS <--> GCS[(Private GCS raw and artifacts)]
  JOBS --> JEV[Official Jev API]
  JOBS -. optional .-> LLM[Approved LLM API]
  OWNER[Owner browser] --> IAP[IAP or verified owner auth]
  IAP --> UI
  UI -->|IAM ID token| API
  API <--> DB
  SECRETS[Secret Manager] --> JOBS
  SECRETS --> API
  JOBS --> LOG[Cloud Logging / Monitoring]
  API --> LOG
  UI --> LOG
```

### 10.1 Resources and starting settings

- One dedicated GCP project (local is free dev environment; optionally separate short-lived staging project later). US region `us-central1` proposed; choose Supabase nearby region if possible. Billing account required even for free-tier eligible usage. Enable only needed APIs. Artifact Registry one Docker repo. GCS private bucket(s), uniform bucket-level access, public access prevention; lifecycle policies on raw and archived artifacts; do not delete current/rollback model versions. Terraform state in separate protected bucket with controlled access, bootstrap manually once. Do not store secret values in Terraform state or outputs.
- `daily-pipeline`: Cloud Run Job, 1 task, parallelism 1, initially 2 vCPU / 2 GiB (adjust after measurement), 30-minute timeout, max 1 retry; use configurable global daily workload budget across retries. First backfill small; queue backlog. `train-ranker`: 1 task, 1 vCPU / 2 GiB, 20-minute timeout, max 1 retry. Use CPU-only models; no GPU. DB advisory lock/run lease prevents overlapping pipeline runs; lock expiry/recovery and idempotent stages. Scheduler daily at 07:00 America/Chicago (configurable); training eligibility daily after pipeline, or use Workflows dependency if same-day dependency required. A scheduler API acceptance is not successful completion; monitor actual job execution. Training can safely use latest committed feedback independent of daily ingestion if schedules overlap. Never publish partial writes.
- FastAPI and Streamlit: Cloud Run services, min instances 0, max 1–2, 1 vCPU / 512 MiB–1 GiB each after profiling, bounded concurrency (e.g. 8 API, 4 UI initially), request-based billing, short API timeout, readiness/startup checks, listen on `$PORT`, non-root images. Streamlit holds WebSocket connections and may incur active compute billing while open; close sessions when idle, monitor costs, and consider lightweight server-rendered FastAPI UI if UI cost dominates. Do not pay for external load balancer, dedicated VPC connector, NAT, GKE, managed Airflow, Cloud SQL, always-on Vertex endpoint, or static IP initially.
- Supabase Free: initialize pgvector/migrations; use TLS-verified connection and compatible IPv4 pooler (session mode or transaction mode with appropriate driver configuration; verify prepared statement behavior). Keep client pools tiny (e.g. 2 connections/service, no overflow until needed), short connect timeouts, least-privileged DB roles. Provider pause/quota/storage limits may break availability; report status and support manual resume/restore. No automatic paid upgrade. Keep schema and data backups (encrypted private GCS or local owner-controlled export) and test restore. Use storage size alerts and archive historical text/feature snapshots in GCS as needed, preserving lineage. Do not delete labels or champion lineage to free space without explicit policy.
- Dashboard private: direct Cloud Run IAP with owner allowlist if supported for the owner's account/OAuth setup; verify eligibility before deployment. If IAP unavailable, use authenticated Cloud Run via local `gcloud run services proxy` for initial demo or implement verified Google OAuth/OIDC owner allowlist. Never enable unauthenticated public access as a workaround. Backend service grants `roles/run.invoker` only to dashboard service account and explicitly authorized operator/CI test identities. Dashboard calls backend with Google-signed ID token audience equal to API URL. IAM-authenticated endpoint may be internet-routable but not publicly invokable; no VPC necessary. Single-user owner mapping server-side; for future multi-user enforce per-user authorization separately. Protect browser sessions and validate user identity on server. Public demo only with synthetic data and separate isolated deployment if approved.

### 10.2 IAM, secrets and CI/CD

- Separate service accounts for ingestion/ranking, training, API, UI, scheduler, and deployment where practical. Minimum bucket/object/database permissions; scheduler only allowed to invoke target jobs; training writes candidate artifacts and registry; API limited to reads and feedback/profile writes; UI no DB credentials. Use Secret Manager for `DATABASE_URL`, `JEV_API_KEY`, optional LLM key. Inject only needed secrets. No user secrets in logs, Git, CI artifacts, Docker build args or Terraform state.
- GitHub Actions PR workflow: `uv sync --frozen`, ruff format/check, mypy where practical, pytest unit + Postgres/pgvector integration, migration check, image build, Terraform fmt/validate and security/secret scanning. Use fixture sources and fake Jev/LLM in CI. Cloud deploy workflow manual approval or protected production environment; WIF/OIDC restricted to exact repo/ref/environment; short-lived credentials, no JSON service-account key. Pin action versions/commit SHAs and dependency lock. Build Linux/amd64 or supported Cloud Run architecture (important for Apple Silicon dev); immutable commit-SHA tags and deploy by digest. Use multi-stage images, separate heavy batch/embedding dependencies from lean API/UI images if size justifies it. Registry cleanup retain deployed and rollback images; avoid building daily if no code change.
- Terraform plan reviewed before apply; define API enablement, bucket/lifecycle, registry, IAM, Secret Manager secret containers, Cloud Run jobs/services, schedule, alerts and budget. Separate secret value injection and Supabase setup/migrations from state. Run DB migrations explicitly before compatible release; use expand/contract migrations, avoid destructive rollback. Verify authenticated smoke tests, manual pipeline run, valid recommendation, feedback persistence and training no-op. Keep previous Cloud Run revision and image digest for rollback. Provide `make deploy-plan` and documented manual apply (no auto-apply by default).

## 11. Cost budget and guardrails

**Target:** $0–10/month recurring for GCP + Jev + free DB under single-user light usage; **planning ceiling:** $15/month unless owner approves more. These are estimates, not guarantees. Local compute/electricity, one-time account credits, optional LLM, taxes, network charges, storage/backup and any paid plan changes may affect cost. Default optional paid generative LLM disabled. Use real billing export/console and provider usage after deployment.

### 11.1 Planning example (30 days)

| Item | Assumption | Estimated monthly |
|---|---|---:|
| Cloud Run daily jobs | 2 vCPU × 20 min/day = 72,000 vCPU-s; 2 GiB × same = 72,000 GiB-s | $0 if free allowance available |
| Training job | 1 vCPU / 2 GiB; 4 × 10 min/month plus short no-op checks | $0 if allowance available |
| API + dashboard | min 0, low active usage; UI WebSocket duration measured | $0–3 |
| Scheduler / Workflows | two schedules, low workflow steps | $0–1 |
| GCS + Artifact Registry | small compressed snapshots/model artifacts and pruned images | $0–2 |
| Supabase | free tier within storage/quota | $0 |
| Jev | 200 new/changed jobs/day × 2,000 tokens + 100 ranking candidates/day × 3,000 tokens = 21M input tokens/month × $0.042/M | ~$0.88 |
| Logging/secrets/network | modest usage | $0–3 |
| Generative LLM | disabled by default | $0 |
| **Illustrative total** | excludes optional services/overages | **~$1–10** |

Cloud Run jobs use instance-based billing (minimum billable duration applies); Google lists monthly free allowances of 240,000 vCPU-seconds and 450,000 GiB-seconds for instance-based billing. Request-based services have different allowances. Free allowances depend on billing account/region/pricing rules and may be shared; do not assume a separate allowance per service or job. Jev official pricing checked 2026-12-05: $0.042 per million input tokens, output free; confirm account access, rate limits and actual usage before enabling. Supabase free DB size is 500 MB and projects may pause with inactivity. Plan for network egress to Supabase and Jev; choose nearby regions and avoid excessive repeated transfers. Storage/image/logging costs can accumulate even when compute scales to zero. Refer to official links in section 15.

### 11.2 Required cost controls

- GCP budget notifications at $5, $10, $15 (or equivalent percentage thresholds); budget alerts are not hard caps. Use Cloud Run maximum instances, job timeouts, retry limits and bounded batch sizes. Do not claim a hard cloud spending guarantee. Add optional kill switch to disable schedules and external inference; manual run remains controlled. Owner approval before enabling additional paid infrastructure.
- Initial app limits: 200 new/changed jobs enriched per day (backlog for overflow), max 100 semantic ranking candidates/day plus bounded exploration/refresh calls, monthly Jev budget $3, daily Jev token/request cap configurable (e.g. 1M tokens/day), optional LLM budget $0. Count calls including retries, reserve budget before calls with atomic DB counters, reconcile against reported usage; if provider usage unavailable use conservative input token estimate. No retries after cap; cache results and fall back to deterministic features/retrieval, surface degraded status. Separate one-time backfill limits.
- Retention starting policy: raw snapshots 30 days unless required for evaluation/lineage (archive selected snapshots); active job text/features + recent closed jobs 90 days in DB where space allows; archive old jobs/immutable feature snapshots to GCS rather than deleting references. Retain feedback, evaluation manifests and current/previous model artifacts. Review free DB usage at 60%, 80%, 90%; prioritize compression and archive, never auto-upgrade. Track GCS/registry bytes and prune unused image tags/artifacts safely. Avoid verbose payload logs; sampling and bounded log retention.
- Add a `cost-report` CLI/UI that shows per-run calls, token estimate/actual, cache hit rates, job runtime, storage size estimate, and projected month cost. Measure before adjusting compute or candidate size.

## 12. Reliability, security and observability

- Idempotent ETL and ranking runs; run IDs, advisory locks/leases, retry-safe stages, transaction boundaries and last-successful publish. Persist a run state machine (`started`, `partial`, `succeeded`, `failed`) with counts. No destructive delete/rebuild on a partial failure. Retry only appropriate failures; quarantine malformed source records. Validate required keys, duplicate keys, enums, dates, vector dimensions and feature schema compatibility. Use bounded HTTP timeouts, exponential backoff/jitter and circuit-breaker/fallback when providers fail.
- Structured JSON logs with run ID, job/source identifier, stage, duration, error category, model version and cost metadata. No full job payloads, resume, personal identifiers or secrets in logs. Monitor batch failures/missed schedules, last successful ingestion/recommendation age >36h, source count drop, invalid extraction rate, cache hit rate, p95 API latency/error rate, DB utilization, feature drift/missingness, feedback class balance, recommendation interest rate and costs. Alert by configured owner channel; avoid excessive alert volume. p95 API target <500 ms warm for reading cached recommendations (initial goal, measure and report cold start separately); daily pipeline target <30 minutes at capped volume. Training and Jev semantic scoring off request path.
- Security/privacy: private owner data, restricted service accounts, encrypted transport/storage, sanitized profile context sent to external providers only after owner consent, minimize retention. TypeSafe's public plan indicates no training on inputs/outputs but zero retention is a distinct offering; review privacy/terms before sending sanitized profile. No raw resume contact info to providers. Treat all job description content as untrusted; model output only validated data, no tools/commands triggered from descriptions. Validate URLs and render text safely; no HTML injection. No broad service-role keys in browser. Document backup/restore, secret rotation, data export/deletion, and incident response. Keep real data outside public repo and demo screenshots scrubbed.

## 13. Repository layout and local developer experience

```text
career-recommender/
  README.md
  pyproject.toml
  uv.lock
  .env.example
  .gitignore
  Makefile
  compose.yaml
  docker/
    batch.Dockerfile
    api.Dockerfile
    ui.Dockerfile
  config/
    sources.example.yaml
    user_profile.example.yaml        # synthetic only
    semantic_questions.yaml
    ranking_rubric.yaml
    pipeline.yaml
  src/career_recommender/
    config.py
    cli.py
    domain/                          # Pydantic models, provider contracts
    sources/                         # greenhouse, lever, ashby, manual
    storage/                         # postgres, local/GCS object adapter
    ingestion/                       # normalize, dedupe, reconcile
    features/                        # regex, Jev, LLM, embeddings, cache
    retrieval/                       # eligibility and dual cosine
    ranking/                         # semantic, supervised, fusion, exploration
    pipelines/                       # daily pipeline, training orchestration
    training/                        # datasets, metrics, gates, registry
    api/                             # FastAPI routes and auth
    observability/                   # logging, cost accounting
  apps/dashboard/                    # Streamlit
  migrations/                        # Alembic
  infra/terraform/                   # modules/env, WIF, budgets, deployment
  .github/workflows/                 # CI, release/deploy (approval)
  tests/
    unit/
    integration/
    e2e/
    fixtures/                        # synthetic / permissible scrubbed samples
  docs/
    architecture.md
    adr/
    runbooks/
    evaluation.md
    cost.md
```

Use a modular monolith, not a distributed microservice for each pipeline task. Required CLI commands (names may vary if documented): `ingest`, `enrich`, `recommend`, `daily-pipeline`, `train-if-ready`, `evaluate`, `rollback`, `cost-report`, `db-migrate`, and `import-job`. Config from environment + versioned YAML, validated on startup. `make bootstrap`, `make local-up`, `make test`, `make demo`, `make local-down` should work with documented prerequisites. Default `APP_ENV=local`, fake providers, seed fixtures and no external paid calls. Live mode explicit; provide `.env.example` placeholders only. Local DB persists across containers; reset command opt-in/destructive. Docker Compose builds database/API/UI and runs batch CLI on demand. No need to run Airflow or MLflow server for basic demo; optional profile for MLflow UI.

## 14. Implementation phases and acceptance criteria

Proceed in sequence. Each phase is independently testable and can be merged. Do not begin cloud provisioning before local vertical slice is accepted; no cloud apply without owner approval.

| Phase | Deliverable | Acceptance criteria |
|---|---|---|
| 0 | Repo scaffolding, local Docker/uv, config, DB migrations, tests | Fresh clone bootstraps; pgvector available; lint/test run without secrets; synthetic sample profile only |
| 1 | Ingestion, normalization, lifecycle | Three ATS adapters with fixtures; manual import; unique keys; replay identical fetch no duplicates; failed source never closes jobs; raw snapshot stored and run counts logged |
| 2 | Feature engineering | Deterministic extraction, versioned Jev provider + fake, optional LLM interface, dual embeddings; invalid outputs quarantined; cache avoids repeated calls; cost limiter tests; annotated extraction benchmark skeleton |
| 3 | Retrieval + cold-start ranking | SQL hard constraints with unknown handling; dual similarity retrieval; Jev direct ranking or deterministic fallback; deterministic fusion interface; sample expected ordering (production DS over pure modeler); exploration and versioned batch publish |
| 4 | Local usable application | FastAPI + dashboard; actual display exposure events and explicit feedback persist after restart; profile versioning; duplicate click/retry safe; latest-run freshness; one-command synthetic end-to-end demo |
| 5 | GCP deployment | Terraform plan, cost estimate, WIF, private Cloud Run services/jobs, GCS/Supabase setup, secrets, billing alerts, max instance limits; approved deploy, authenticated smoke test, scheduled run works with laptop off; no public resume/feedback exposure |
| 6 | Feedback and initial supervised ranker | Time-aware dataset, leakage checks, logistic regression with versioned features, MLflow tracking/export, eligibility no-op; use actual labels only for claims; synthetic fixtures test mechanics |
| 7 | Ensemble and continuous training | LightGBM challenger, RRF weight tuning, fresh temporal promotion holdout, tested gates and rollback; no auto-promotion with inadequate evidence; complete lineage; old champion retained on simulated failures |
| 8 | Monitoring and benchmarking | Cost/latency reports, failure drill (source down, Jev down, DB interruption, failed model promotion), retrieval/ranking metrics with judged pools, baseline comparisons, architecture/runbook and sanitized demo |

**Suggested definition of MVP:** Phases 0–4, local running recommender with real sources where enabled and durable feedback. Deploy phase 5 promptly once it works so labels accumulate while implementing phases 6–8. Do not add Airflow, a hosted MLflow server, an ANN index, cloud GPU or paid LLM merely for resume keywords. Each added component needs a measurable requirement.

### 14.1 Portfolio evaluation (do not fabricate results)

Compare deterministic weighted similarity, Jev-only, supervised-only and hybrid policies on the same judged candidates and fresh evaluation groups. Perform ablations of Jev semantic features and separate goal/resume embeddings; record metrics, latency and cost. For LinkedIn comparison, manually collect top K visible recommendations from each source over several weeks where permitted; deduplicate pooled jobs, blind/randomize source during labeling, measure Precision@K, preference violations and unique relevant discoveries, noting differing source coverage and partially judged data. Do not scrape LinkedIn or infer recall over the entire job market. Report sample size, uncertainty and actual measured costs. Useful README deliverables: architecture, setup, representative synthetic demo, model card, measured evaluation table, latency/cost breakdown, CI status, reproducibility and incident/rollback demonstration.

### 14.2 Outstanding decisions / blockers

- Real employer board coverage is the biggest product constraint, especially Workday-based established companies. Build a target list and coverage report; do not claim market completeness.
- Jev API access, actual model response format, rate limits, retention and token billing must be verified with the owner's account. Optional LLM provider and exact extraction rubric remain choices after benchmarking. Open-weight models must be license-checked and pinned.
- Cloud deployment requires GCP billing project, GitHub repo, Supabase project, owner authentication setup, region and secrets. IAP support depends on account configuration; use verified private fallback if needed. No resources have been provisioned by this specification.
- Feedback volume/class balance and fully judged sessions determine when supervised training/promotion is credible. Thresholds, retrieval weights, K, budget and resource sizes above are initial proposed defaults, not proven optimums.
- Supabase storage, network egress, active WebSockets and one-time backfill can exceed assumptions. Keep fallback, budget alert, pause/kill-switch and explicit upgrade approval.

## 15. Vendor references (verify before implementation)

Official docs/pricing consulted for this specification or useful implementation references; vendor interfaces and prices can change.

- Greenhouse Job Board API: https://developers.greenhouse.io/job-board.html
- Lever Postings API: https://github.com/lever/postings-api
- Ashby public job postings: https://developers.ashbyhq.com/docs/public-job-posting-api
- Adzuna developer API (optional, review terms): https://developer.adzuna.com/
- TypeSafe AI Jev official documentation: https://docs.typesafe.ai/ ; pricing: https://typesafe.ai/pricing
- Cloud Run pricing: https://cloud.google.com/run/pricing ; jobs scheduling: https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule
- Cloud Run billing settings: https://docs.cloud.google.com/run/docs/configuring/billing-settings
- Cloud Run IAP: https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run ; authentication: https://docs.cloud.google.com/run/docs/authenticating/overview
- Cloud Scheduler pricing: https://cloud.google.com/scheduler/pricing ; Workflows: https://cloud.google.com/workflows/pricing
- GCS pricing: https://cloud.google.com/storage/pricing ; Artifact Registry: https://cloud.google.com/artifact-registry/pricing
- GCP Workload Identity Federation for CI: https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines
- Supabase pricing: https://supabase.com/pricing ; Postgres connections: https://supabase.com/docs/guides/database/connecting-to-postgres
- pgvector: https://github.com/pgvector/pgvector ; Sentence Transformers: https://www.sbert.net/ ; BGE model card: https://huggingface.co/BAAI/bge-small-en-v1.5
- MLflow documentation: https://mlflow.org/docs/latest/ ; LightGBM: https://lightgbm.readthedocs.io/

**First task for Codex:** implement Phase 0 and a Phase 1 vertical slice with one fixture-backed Greenhouse adapter, DB migration, raw object-store interface, and repeatable ingestion test. Document local commands. Then extend the remaining adapters and proceed phase by phase. Do not provision cloud resources or enable paid inference in this first task.
