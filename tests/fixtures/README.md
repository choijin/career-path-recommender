# Synthetic fixtures

Every employer, job, requisition identifier, description, and URL in this directory
is synthetic. No fixture is a captured employer response or evidence of live source
coverage. The configured synthetic board is used only for local file reads.

The Greenhouse fixture shape follows the public [Job Board API documentation](https://developers.greenhouse.io/job-board.html):
`jobs`, integer posting `id`, `absolute_url`, HTML `content`, `location.name`,
`updated_at`, and `meta.total`. `updated_at` is an update date, not publication date.

- `complete.json`: two distinct postings with the same title; both must be retained.
- `empty.json`: a successful complete board snapshot with no postings.
- `partial.json`: an incomplete snapshot; it must never close missing jobs.
- `malformed.json`: an invalid record retained in raw storage for inspection.
