"""Small, deterministic normalization helpers for source records."""

from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from career_recommender.domain.contracts import SourceJob


class _DescriptionParser(HTMLParser):
    """Keep readable text and section breaks, discarding executable markup."""

    block_tags = {
        "br",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "p",
        "section",
        "table",
        "tr",
        "ul",
        "ol",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.ignored_tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self.ignored_tags.append(tag)
        elif not self.ignored_tags and tag in self.block_tags:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.ignored_tags:
            self.ignored_tags.remove(tag)
        elif not self.ignored_tags and tag in self.block_tags:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.ignored_tags:
            self.text_parts.append(data)


def normalize_html(value: str) -> str:
    """Decode Greenhouse's escaped HTML and retain plain-text paragraphs."""
    # Greenhouse can return HTML entities encoded a second time in JSON content.
    decoded_text = unescape(unescape(value))
    parser = _DescriptionParser()
    parser.feed(decoded_text)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.text_parts).splitlines())
    return "\n".join(line for line in lines if line)


def normalize_url(value: str) -> str:
    """Accept ordinary source links without credentials or unsafe schemes."""
    if any(character.isspace() or ord(character) < 32 for character in value):
        raise ValueError("Source URL contains whitespace or control characters")
    parsed_url = urlsplit(value)
    if (
        parsed_url.scheme.lower() not in {"http", "https"}
        or not parsed_url.hostname
        or parsed_url.username is not None
        or parsed_url.password is not None
    ):
        raise ValueError("Source URL must be an HTTP(S) link without credentials")
    # Accessing port also rejects malformed or out-of-range port numbers.
    _ = parsed_url.port
    return urlunsplit(
        (
            parsed_url.scheme.lower(),
            parsed_url.netloc.lower(),
            parsed_url.path,
            parsed_url.query,
            "",
        )
    )


def _optional_timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Source timestamp must be ISO 8601 text")
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Source timestamp must include a timezone")
    return timestamp.astimezone(UTC)


def normalize_greenhouse_job(record: dict[str, Any], employer: str) -> SourceJob:
    """Map documented Greenhouse fields without guessing unavailable facts."""
    external_job_id = record.get("id")
    if isinstance(external_job_id, bool) or not isinstance(external_job_id, int):
        raise ValueError("Greenhouse job id must be an integer")
    if external_job_id <= 0:
        raise ValueError("Greenhouse job id must be positive")

    title = record.get("title")
    apply_url = record.get("absolute_url")
    content = record.get("content")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Greenhouse title is required")
    if not isinstance(apply_url, str) or not isinstance(content, str):
        raise ValueError("Greenhouse URL and content must be text")

    location = record.get("location")
    location_name = location.get("name") if isinstance(location, dict) else None
    if location_name is not None and not isinstance(location_name, str):
        raise ValueError("Greenhouse location name must be text or null")
    normalized_location = " ".join(location_name.split()) if location_name else ""
    source_updated_at = _optional_timestamp(record.get("updated_at"))

    provenance: dict[str, Any] = {
        "title": {"method": "api", "field": "title"},
        "company": {"method": "source_config", "field": "employer"},
        "apply_url": {"method": "api", "field": "absolute_url"},
        "locations": {
            "method": "api" if normalized_location else "unknown",
            "field": "location.name",
        },
        "description_text": {"method": "deterministic", "field": "content"},
        "published_at": {"method": "unknown", "reason": "not supplied by this API"},
        "source_updated_at": {
            "method": "api" if source_updated_at else "unknown",
            "field": "updated_at",
        },
        "normalizer_version": "greenhouse-v1",
    }
    return SourceJob(
        external_job_id=str(external_job_id),
        title=" ".join(title.split()),
        company=" ".join(employer.split()),
        apply_url=normalize_url(apply_url),
        locations=[normalized_location] if normalized_location else [],
        description_text=normalize_html(content),
        published_at=None,
        source_updated_at=source_updated_at,
        provenance=provenance,
        original_fields=record,
    )
