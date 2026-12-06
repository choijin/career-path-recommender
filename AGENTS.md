# Project guidance

- Keep responses concise. Explain important decisions and limitations plainly.
- Treat `JOB_RECOMMENDER_SPEC.md` as the architecture and requirements specification.
  Check `docs/phase-status.md` for implemented scope; do not assume later phases exist.
- Before implementation, give a short plan and identify architectural conflicts or prerequisites.
  Work incrementally; verify acceptance criteria and update relevant documentation after each phase.
- Prefer meaningful names, small functions, explicit logic, and a modular monolith.
  Avoid unnecessary abstractions and dependencies; code should be easy to learn from.
- Keep providers behind the existing contracts. Use synthetic fixtures and offline tests by default.
  Preserve unknown values, provenance, idempotency, safe closure, and immutable history.
- Never commit resumes, secrets, actual feedback, database dumps, or private raw data.
- Obtain approval before cloud provisioning/deployment, paid API usage, or unnecessary dependencies.
  Record material architectural decisions in `docs/adr/`.

## Verification

- Use `uv` and the frozen lockfile. Run `make test` for Python changes.
- Run `make local-up` and `make test-integration` for database or ingestion changes.
  Integration tests must use disposable schemas and actual migrations.
- Build/test the batch image when changing container packaging. For documentation-only changes,
  validate relevant links/configuration without rerunning unrelated application tests.
- Report what passed, what could not run, and remaining issues. Never invent results or coverage.

## Git

- After completing and verifying implementation changes, create a focused local commit unless the
  user requests otherwise. Advice/review-only tasks do not require a commit.
- Stage only files belonging to the current task. Preserve unrelated edits and untracked files;
  inspect the staged diff before committing. Do not amend commits or rewrite history unless asked.
- Use concise Conventional Commits: `type(scope): imperative summary` (aim for at most 72 characters).
  Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `build`, `ci`, `perf`.
  Examples: `feat(ingestion): add lever adapter`, `fix(lifecycle): preserve jobs on partial fetch`.
- Run configured commitlint checks when available. Do not add a Node dependency solely for commit
  formatting without approval; follow the format above when no commitlint tool is configured.
- **Always ask for and receive explicit approval before each push**, including force pushes or
  commands/workflows that push indirectly. Local commit authorization does not authorize pushing.

## Project skills

For these workflows, read the matching local skill before proceeding. Skills live under
`.codex/skills/` as requested; these explicit links provide routing for this repository.

- Phase implementation/acceptance: [.codex/skills/deliver-phase/SKILL.md](.codex/skills/deliver-phase/SKILL.md)
- Adding/changing an ATS adapter: [.codex/skills/add-job-source/SKILL.md](.codex/skills/add-job-source/SKILL.md)
- Schema/migration changes: [.codex/skills/change-database/SKILL.md](.codex/skills/change-database/SKILL.md)
