import json
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from career_recommender.cli import main
from career_recommender.config import load_sources
from career_recommender.ingestion.service import ingest_board
from career_recommender.sources.lever import LeverFixtureSource
from career_recommender.storage.models import Job, JobSource, JobVersion, Source, SourceRun
from career_recommender.storage.objects import LocalObjectStore

pytestmark = pytest.mark.integration


def test_lever_replay_and_content_changes(
    database_engine: Engine,
    object_store: LocalObjectStore,
    tmp_path: Path,
) -> None:
    config = load_sources(Path("config/sources.lever.example.yaml"))[0]
    adapter = LeverFixtureSource()
    first = ingest_board(database_engine, object_store, config, adapter)
    with Session(database_engine) as session:
        first_jobs = {job.id: job.first_seen_at for job in session.scalars(select(Job))}
    replay = ingest_board(database_engine, object_store, config, adapter)
    assert first.counts["new"] == 2
    assert replay.counts["new"] == replay.counts["changed"] == 0
    assert replay.counts["unchanged"] == 2
    with Session(database_engine) as session:
        assert {job.id: job.first_seen_at for job in session.scalars(select(Job))} == first_jobs
        assert session.scalar(select(func.count(JobVersion.id))) == 2
        runs = list(session.scalars(select(SourceRun)))
        assert runs[0].raw_object_uri == runs[1].raw_object_uri
        assert runs[0].manifest_uri is not None
    payload = json.loads(config.fixture_path.read_text())
    payload[0]["descriptionPlain"] = "Build more reliable serving infrastructure."
    fixture = tmp_path / "changed.json"
    fixture.write_text(json.dumps(payload))
    changed = ingest_board(
        database_engine, object_store, config.model_copy(update={"fixture_path": fixture}), adapter
    )
    assert changed.counts["changed"] == 1
    with Session(database_engine) as session:
        assert session.scalar(select(func.count(Job.id))) == 2
        assert session.scalar(select(func.count(JobVersion.id))) == 3


@pytest.mark.parametrize("failure", ["partial", "malformed", "failed"])
def test_lever_only_complete_snapshots_close_jobs(
    database_engine: Engine,
    object_store: LocalObjectStore,
    failure: str,
) -> None:
    config = load_sources(Path("config/sources.lever.example.yaml"))[0]
    adapter = LeverFixtureSource()
    ingest_board(database_engine, object_store, config, adapter)
    empty = config.model_copy(update={"fixture_path": config.fixture_path.with_name("empty.json")})
    assert ingest_board(database_engine, object_store, empty, adapter).counts["closed"] == 0
    if failure == "partial":
        bad = empty.model_copy(update={"fixture_is_complete": False})
    else:
        name = "malformed.json" if failure == "malformed" else "missing.json"
        bad = config.model_copy(update={"fixture_path": config.fixture_path.with_name(name)})
    result = ingest_board(database_engine, object_store, bad, adapter)
    assert result.status == ("failed" if failure == "failed" else "partial")
    with Session(database_engine) as session:
        assert all(job.status == "active" for job in session.scalars(select(Job)))
        assert all(link.missing_snapshots == 1 for link in session.scalars(select(JobSource)))
    assert ingest_board(database_engine, object_store, empty, adapter).counts["closed"] == 2
    assert ingest_board(database_engine, object_store, config, adapter).counts["reopened"] == 2


def test_cli_ingests_mixed_providers_in_isolated_database(
    database_engine: Engine,
    object_store: LocalObjectStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sources = load_sources(Path("config/sources.example.yaml")) + load_sources(
        Path("config/sources.lever.example.yaml")
    )
    mixed_config = tmp_path / "mixed.json"
    mixed_config.write_text(
        json.dumps(
            {"schema_version": 1, "sources": [source.model_dump(mode="json") for source in sources]}
        )
    )
    # Reuse the migrated isolated engine instead of opening the application's public schema.
    monkeypatch.setattr("career_recommender.cli.create_database_engine", lambda _: database_engine)
    monkeypatch.setenv("OBJECT_STORE_PATH", str(object_store.root))
    monkeypatch.setattr(
        "sys.argv", ["career-recommender", "ingest", "--sources", str(mixed_config)]
    )
    assert main() == 0
    assert main() == 0
    with Session(database_engine) as session:
        assert set(session.scalars(select(Source.provider))) == {"greenhouse", "lever"}
        assert session.scalar(select(func.count(Job.id))) == 4
        assert session.scalar(select(func.count(JobVersion.id))) == 4
        assert session.scalar(select(func.count(SourceRun.id))) == 4
