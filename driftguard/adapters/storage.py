"""StorageAdapter: the seam between local named volumes and S3-compatible object storage (R2)."""

from __future__ import annotations

import io
import json
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import pandas as pd


class StorageAdapter(ABC):
    """Key/value blob storage. Keys are POSIX-style relative paths (``batches/b1.parquet``)."""

    @abstractmethod
    def read_bytes(self, key: str) -> bytes: ...

    @abstractmethod
    def write_bytes(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def atomic_write(self, key: str, data: bytes) -> None:
        """Readers must never observe a partially-written object."""

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def list(self, prefix: str = "") -> list[str]: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    # -- helpers built on the primitives ---------------------------------
    def read_json(self, key: str) -> Any:
        return json.loads(self.read_bytes(key))

    def write_json(self, key: str, obj: Any, *, atomic: bool = True) -> None:
        data = json.dumps(obj, indent=2, default=str).encode()
        (self.atomic_write if atomic else self.write_bytes)(key, data)

    def read_parquet(self, key: str) -> pd.DataFrame:
        return pd.read_parquet(io.BytesIO(self.read_bytes(key)))

    def write_parquet(self, key: str, df: pd.DataFrame, *, atomic: bool = True) -> None:
        buf = io.BytesIO()
        df.to_parquet(buf, index=False)
        (self.atomic_write if atomic else self.write_bytes)(key, buf.getvalue())


class LocalFSStorage(StorageAdapter):
    """Files under ``root``; atomic_write = write ``<key>.tmp`` then ``os.replace``."""

    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents and p != self.root.resolve():
            raise ValueError(f"key escapes storage root: {key!r}")
        return p

    def read_bytes(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            raise FileNotFoundError(key) from None

    def write_bytes(self, key: str, data: bytes) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def atomic_write(self, key: str, data: bytes) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, p)  # POSIX atomic rename: readers see old or new, never partial
        finally:
            if tmp.exists():
                tmp.unlink()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def list(self, prefix: str = "") -> list[str]:
        if not self.root.exists():
            return []
        keys = (
            p.relative_to(self.root).as_posix()
            for p in self.root.rglob("*")
            if p.is_file() and not p.name.endswith(".tmp")
        )
        return sorted(k for k in keys if k.startswith(prefix))

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class R2Storage(StorageAdapter):
    """Cloudflare R2 / any S3-compatible bucket, namespaced by ``prefix``.

    S3 PUTs are atomic per object, so ``atomic_write`` is a plain put.
    """

    def __init__(self, bucket: str, prefix: str = "", client: Any = None, **client_kwargs: Any):
        if client is None:
            import boto3

            client = boto3.client("s3", **client_kwargs)
        self.client = client
        self.bucket = bucket
        self.prefix = prefix

    def _k(self, key: str) -> str:
        return f"{self.prefix}{key}"

    def read_bytes(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=self._k(key))["Body"].read()
        except self.client.exceptions.NoSuchKey:
            raise FileNotFoundError(key) from None

    def write_bytes(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=self._k(key), Body=data)

    def atomic_write(self, key: str, data: bytes) -> None:
        self.write_bytes(key, data)

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=self._k(key))
            return True
        except ClientError:
            return False

    def list(self, prefix: str = "") -> list[str]:
        out: list[str] = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=self._k(prefix)):
            out.extend(o["Key"][len(self.prefix):] for o in page.get("Contents", []))
        return sorted(out)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._k(key))


def build_storages(settings: Any) -> tuple[StorageAdapter, StorageAdapter]:
    """Return (data_storage, model_storage) for the configured mode."""
    if settings.mode == "lambda":
        import boto3

        # IAM role credentials from the Lambda environment; plain AWS S3 endpoint
        client = boto3.client("s3")
        return (
            R2Storage(settings.s3_bucket, prefix="data/", client=client),
            R2Storage(settings.s3_bucket, prefix="models/", client=client),
        )
    if settings.mode == "cloud":
        kwargs: dict[str, Any] = {}
        if settings.r2_endpoint_url:
            kwargs["endpoint_url"] = settings.r2_endpoint_url
        if settings.r2_access_key_id:
            kwargs["aws_access_key_id"] = settings.r2_access_key_id
            kwargs["aws_secret_access_key"] = settings.r2_secret_access_key
        import boto3

        client = boto3.client("s3", region_name="auto" if settings.r2_endpoint_url else None, **kwargs)
        return (
            R2Storage(settings.r2_bucket, prefix="data/", client=client),
            R2Storage(settings.r2_bucket, prefix="models/", client=client),
        )
    return LocalFSStorage(settings.data_dir), LocalFSStorage(settings.models_dir)
