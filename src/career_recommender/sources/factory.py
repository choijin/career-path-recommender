"""Choose an offline adapter from validated source configuration."""

from career_recommender.domain.contracts import JobSource, SourceConfig
from career_recommender.sources.greenhouse import GreenhouseFixtureSource
from career_recommender.sources.lever import LeverFixtureSource


def create_fixture_source(source_config: SourceConfig, max_response_bytes: int) -> JobSource:
    if not source_config.is_fixture:
        raise ValueError("Live sources are not enabled")
    if source_config.provider == "greenhouse":
        return GreenhouseFixtureSource(max_response_bytes)
    if source_config.provider == "lever":
        return LeverFixtureSource(max_response_bytes)
    raise ValueError("Unsupported fixture source provider")
