"""Object-store behavior using synthetic payloads only."""

import gzip
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote, urlparse
from uuid import uuid4

import pytest

from career_recommender.storage.objects import LocalObjectStore


def local_path(object_uri: str) -> Path:
    parsed_uri = urlparse(object_uri)
    assert parsed_uri.scheme == "file"
    return Path(unquote(parsed_uri.path))


def test_raw_payload_is_compressed_and_named_by_original_checksum(tmp_path: Path) -> None:
    payload = b'{"jobs": [{"id": 1, "title": "Synthetic role"}]}'
    object_store = LocalObjectStore(tmp_path)

    blob_path = local_path(object_store.put_raw(payload))

    checksum = hashlib.sha256(payload).hexdigest()
    assert blob_path == tmp_path / "blobs" / "sha256" / checksum[:2] / f"{checksum}.json.gz"
    assert gzip.decompress(blob_path.read_bytes()) == payload


def test_identical_payload_reuses_blob_without_rewriting(tmp_path: Path) -> None:
    object_store = LocalObjectStore(tmp_path)
    payload = b'{"jobs": []}'
    first_uri = object_store.put_raw(payload)
    first_modified_at = local_path(first_uri).stat().st_mtime_ns

    assert object_store.put_raw(payload) == first_uri
    assert local_path(first_uri).stat().st_mtime_ns == first_modified_at
    assert len(list(tmp_path.rglob("*.json.gz"))) == 1


def test_compression_is_reproducible_in_different_roots(tmp_path: Path) -> None:
    payload = b'{"jobs": []}'
    first_path = local_path(LocalObjectStore(tmp_path / "first").put_raw(payload))
    second_path = local_path(LocalObjectStore(tmp_path / "second").put_raw(payload))

    assert first_path.read_bytes() == second_path.read_bytes()


def test_run_manifests_are_separate_and_preserve_metadata(tmp_path: Path) -> None:
    object_store = LocalObjectStore(tmp_path)
    first_run_id = uuid4()
    manifest = {"schema_version": 1, "source": "synthetic", "complete": True}

    first_path = local_path(object_store.put_manifest(first_run_id, manifest))
    second_path = local_path(object_store.put_manifest(uuid4(), manifest))

    assert first_path == tmp_path / "manifests" / f"{first_run_id}.json"
    assert first_path != second_path
    assert json.loads(first_path.read_text()) == manifest
    assert not list(tmp_path.rglob(".*"))


def test_failed_replace_removes_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_replace(source: Path, destination: Path) -> None:
        raise OSError("Synthetic storage failure")

    monkeypatch.setattr("career_recommender.storage.objects.os.replace", fail_replace)

    with pytest.raises(OSError, match="Synthetic storage failure"):
        LocalObjectStore(tmp_path).put_raw(b'{"jobs": []}')

    assert not list(tmp_path.rglob("*.*"))


def test_manifest_cannot_escape_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        LocalObjectStore(tmp_path).put_manifest("../outside", {})  # type: ignore[arg-type]

    assert not list(tmp_path.iterdir())
