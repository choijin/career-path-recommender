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

## Lever

`lever/` follows the [official Lever Postings API](https://github.com/lever/postings-api):
a JSON array with `id`, `text`, `categories`, `descriptionPlain`/`description`, `lists`,
`additionalPlain`/`additional`, `applyUrl`, and `hostedUrl`. No dates are inferred from undocumented
fields. Structured role/salary fields remain in the raw payload for later extraction phases.

- `complete.json`: two synthetic postings with the same title and different IDs.
- `empty.json`: an empty postings array.
- `malformed.json`: an unusable posting preserved in raw storage.

Completeness is declared outside the API payload using `fixture_is_complete` in the source config.
Both complete and partial captures can contain the same array shape; tests use this flag to simulate
incomplete capture/pagination without inventing API response metadata. Malformed/duplicate records
always force partial status even when the flag is true. A future live adapter must establish actual
unfiltered board completeness by exhausting documented pagination before allowing closure.
