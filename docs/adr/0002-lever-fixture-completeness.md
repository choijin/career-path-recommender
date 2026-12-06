# ADR 0002: Declare Lever fixture completeness outside the API response

Date: 2026-12-06. Status: accepted for offline fixtures.

## Context

The [official Lever Postings API](https://github.com/lever/postings-api), reviewed on 2026-12-06,
returns a postings array and documents `skip`/`limit` pagination. A raw array cannot prove that
an entire unfiltered board has been captured. Treating any valid array as complete could close
jobs after two repeated partial captures.

## Decision

Keep fixtures API-shaped. Add `fixture_is_complete`, default false, to source configuration.
Lever requires this explicit fixture capture declaration as well as valid unique records before
returning complete success. The flag is recorded in raw manifests. Greenhouse continues using
its validated `meta.total`; its behavior is unchanged. Existing database contracts support both
providers without schema changes.

Read bounded fixtures and decode duplicate JSON fields through shared helpers. Select adapters
from each source's provider in the CLI; keep normalization separate from lifecycle and storage.
Retain unknown publication/update dates because these fields are not documented in the public
Lever field contract. No new dependency or live fetcher is introduced.

## Consequences

Partial, failed, malformed, and duplicate captures cannot advance missing counters. Tests can
exercise pagination-like incompleteness without fabricated API metadata. Fixture configuration
is trusted operator input, not evidence of live board coverage. Before live use, completeness
must come from actual bounded pagination, with verified host/region, terms, retries, and response
limits. The fixture declaration must never substitute for those checks.
