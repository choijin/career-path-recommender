"""Normalize documented Lever fields without inferring dates or role attributes."""

from typing import Any

from career_recommender.domain.contracts import SourceJob
from career_recommender.ingestion.normalize import normalize_html, normalize_url


def _plain_text(value: str) -> str:
    return "\n".join(" ".join(line.split()) for line in value.splitlines() if line.strip())


def _description_section(record: dict[str, Any], name: str) -> str:
    """Prefer the API's plain field and use its HTML counterpart only when missing."""
    plain = record.get(f"{name}Plain")
    if plain is not None:
        if not isinstance(plain, str):
            raise ValueError("Lever plain description must be text")
        if plain.strip():
            return _plain_text(plain)
    html = record.get(name)
    if html is None:
        return ""
    if not isinstance(html, str):
        raise ValueError("Lever HTML description must be text")
    return normalize_html(html)


def normalize_lever_job(record: dict[str, Any], employer: str) -> SourceJob:
    external_id = record.get("id")
    title = record.get("text")
    apply_url = record.get("applyUrl")
    if not isinstance(external_id, str) or not external_id.strip():
        raise ValueError("Lever job id must be nonempty text")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Lever job title must be nonempty text")
    if not isinstance(apply_url, str):
        raise ValueError("Lever applyUrl must be text")

    categories = record.get("categories")
    if categories is None:
        categories = {}
    if not isinstance(categories, dict):
        raise ValueError("Lever categories must be an object")
    locations = categories.get("allLocations")
    location_field = "categories.allLocations"
    if locations is None:
        primary_location = categories.get("location")
        locations = [] if primary_location is None else [primary_location]
        location_field = "categories.location"
    if not isinstance(locations, list) or any(not isinstance(item, str) for item in locations):
        raise ValueError("Lever locations must be a list of text")
    normalized_locations = []
    for location in locations:
        normalized_location = " ".join(location.split())
        if normalized_location and normalized_location not in normalized_locations:
            normalized_locations.append(normalized_location)

    sections = [_description_section(record, "description")]
    lists = record.get("lists")
    if lists is None:
        lists = []
    if not isinstance(lists, list):
        raise ValueError("Lever lists must be an array")
    for section in lists:
        if not isinstance(section, dict):
            raise ValueError("Lever description list must be an object")
        heading, content = section.get("text"), section.get("content")
        if not isinstance(heading, str) or not isinstance(content, str):
            raise ValueError("Lever list heading and content must be text")
        sections.extend([_plain_text(heading), normalize_html(content)])
    sections.append(_description_section(record, "additional"))

    return SourceJob(
        external_job_id=external_id,
        title=" ".join(title.split()),
        company=" ".join(employer.split()),
        apply_url=normalize_url(apply_url),
        locations=normalized_locations,
        description_text="\n".join(section for section in sections if section),
        provenance={
            "title": {"method": "api", "field": "text"},
            "company": {"method": "source_config", "field": "employer"},
            "apply_url": {"method": "api", "field": "applyUrl"},
            "locations": {
                "method": "api" if normalized_locations else "unknown",
                "field": location_field,
            },
            "description_text": {
                "method": "deterministic",
                "fields": ["descriptionPlain/description", "lists", "additionalPlain/additional"],
            },
            "published_at": {"method": "unknown", "reason": "not documented by the public API"},
            "source_updated_at": {
                "method": "unknown",
                "reason": "not documented by the public API",
            },
            "normalizer_version": "lever-v1",
        },
        original_fields=record,
    )
