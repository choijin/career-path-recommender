---
name: deliver-phase
description: Implement or verify a project phase or vertical slice against JOB_RECOMMENDER_SPEC.md and document its acceptance status.
---

# Deliver a phase

Read the relevant specification sections and `docs/phase-status.md`. Distinguish the requested
slice from the full phase; the initial Greenhouse slice does not complete all of Phase 1.

Before editing, state the scope, short implementation plan, acceptance checks, and blockers.
Use existing modules and provider boundaries. Introduce only components needed by this increment;
leave future CLI commands and integrations unimplemented rather than adding misleading stubs.

Translate acceptance criteria into focused behavioral checks. Use offline synthetic fixtures and
real PostgreSQL migrations where persistence matters. Run the relevant Makefile checks and record
their actual results. Do not claim a GitHub CI run or deployment from local configuration alone.

Update setup instructions when commands change, record material decisions as ADRs, and update
`docs/phase-status.md` with completed criteria and remaining scope. Report any verification that
could not run. Follow the repository's commit and push rules.
