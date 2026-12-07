"""Convert one Greenhouse posting into the common SourceJob contract."""

from datetime import UTC, datetime
from typing import Any

from career_recommender.domain.contracts import SourceJob
from career_recommender.ingestion.normalize import normalize_html, normalize_url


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
