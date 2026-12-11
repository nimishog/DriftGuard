"""StorageAdapter: the seam between local named volumes and S3-compatible object storage (R2)."""

from __future__ import annotations

import io
import json
from abc import ABC, abstractmethod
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
        raise NotImplementedError

    def read_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    def write_bytes(self, key: str, data: bytes) -> None:
        raise NotImplementedError

    def atomic_write(self, key: str, data: bytes) -> None:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def list(self, prefix: str = "") -> list[str]:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError


class R2Storage(StorageAdapter):
    """Cloudflare R2 / any S3-compatible bucket, namespaced by ``prefix``."""

    def __init__(self, bucket: str, prefix: str = "", client: Any = None, **client_kwargs: Any):
        raise NotImplementedError

    def read_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    def write_bytes(self, key: str, data: bytes) -> None:
        raise NotImplementedError

    def atomic_write(self, key: str, data: bytes) -> None:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def list(self, prefix: str = "") -> list[str]:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError


def build_storages(settings: Any) -> tuple[StorageAdapter, StorageAdapter]:
    """Return (data_storage, model_storage) for the configured mode."""
    raise NotImplementedError
