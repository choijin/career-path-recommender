"""Portable object-store contract and an atomic local filesystem implementation."""

import gzip
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID


class ObjectStore(Protocol):
    """Store raw source payloads and their per-run manifests."""

    def put_raw(self, payload: bytes) -> str:
        """Return the URI of a compressed, content-addressed payload."""
        ...

    def put_manifest(self, run_id: UUID, manifest: dict[str, Any]) -> str:
        """Return the URI of a run manifest; the caller supplies its schema version."""
        ...


class LocalObjectStore:
    """Write objects beneath a trusted local root and return absolute file:// URIs.

    Blob names are SHA-256 checksums of the original payload. A repeated payload
    reuses its existing blob; manifests preserve each ingestion run separately.
    """

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def put_raw(self, payload: bytes) -> str:
        checksum = hashlib.sha256(payload).hexdigest()
        blob_path = self.root / "blobs" / "sha256" / checksum[:2] / f"{checksum}.json.gz"
        if not blob_path.exists():
            compressed_payload = io.BytesIO()
            # An empty filename and fixed timestamp make gzip output reproducible.
            with gzip.GzipFile(fileobj=compressed_payload, mode="wb", filename="", mtime=0) as blob:
                blob.write(payload)
            self._write_atomically(blob_path, compressed_payload.getvalue())
        return blob_path.as_uri()

    def put_manifest(self, run_id: UUID, manifest: dict[str, Any]) -> str:
        # UUID conversion prevents a caller from introducing path components.
        manifest_path = self.root / "manifests" / f"{UUID(str(run_id))}.json"
        manifest_bytes = (
            json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
            + "\n"
        ).encode("utf-8")
        self._write_atomically(manifest_path, manifest_bytes)
        return manifest_path.as_uri()

    @staticmethod
    def _write_atomically(destination: Path, content: bytes) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=destination.parent, prefix=f".{destination.name}.", delete=False
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, destination)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
