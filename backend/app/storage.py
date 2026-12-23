"""Storage abstraction with an S3 backend and a local-filesystem fallback.

Originals, page images and rendered outputs are written through this layer so
the rest of the pipeline does not care whether it is talking to S3 or disk.
"""
from __future__ import annotations

import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from .config import Settings, get_settings

_CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".musicxml": "application/vnd.recordare.musicxml+xml",
    ".xml": "application/xml",
    ".mid": "audio/midi",
    ".mp3": "audio/mpeg",
    ".solfa": "text/plain; charset=utf-8",
    ".pdf": "application/pdf",
    ".txt": "text/plain; charset=utf-8",
    ".json": "application/json",
}


def content_type(path: Path) -> str:
    return _CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


class Storage(ABC):
    @abstractmethod
    def save_file(self, key: str, path: Path) -> str:
        """Persist a file under ``key`` and return a retrievable URL."""


class LocalStorage(Storage):
    """Writes objects under ``data_dir/store`` and serves them via the API."""

    def __init__(self, settings: Settings):
        self.root = settings.data_dir / "store"
        self.root.mkdir(parents=True, exist_ok=True)
        self._base_url = settings.public_base_url.rstrip("/")

    def save_file(self, key: str, path: Path) -> str:
        dest = self.local_path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        return f"{self._base_url}/files/{key}"

    def local_path(self, key: str) -> Path:
        return self.root / key


class S3Storage(Storage):
    def __init__(self, settings: Settings):
        import boto3  # imported lazily so local dev needs no AWS deps configured

        self.bucket = settings.s3_bucket
        client_kwargs = {"region_name": settings.s3_region}
        if settings.aws_access_key_id and settings.aws_secret_access_key:
            client_kwargs.update(
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
            )
        if settings.s3_endpoint_url:
            client_kwargs["endpoint_url"] = settings.s3_endpoint_url
            self._base_url = f"{settings.s3_endpoint_url.rstrip('/')}/{self.bucket}"
        else:
            self._base_url = f"https://{self.bucket}.s3.{settings.s3_region}.amazonaws.com"
        self.client = boto3.client("s3", **client_kwargs)

    def save_file(self, key: str, path: Path) -> str:
        self.client.upload_file(
            str(path), self.bucket, key, ExtraArgs={"ContentType": content_type(path)}
        )
        return f"{self._base_url}/{key}"


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        settings = get_settings()
        if settings.storage_backend == "s3":
            _storage = S3Storage(settings)
        else:
            _storage = LocalStorage(settings)
    return _storage
