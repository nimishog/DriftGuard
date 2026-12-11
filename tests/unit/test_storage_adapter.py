"""StorageAdapter contract — every implementation must pass the same tests."""

import os

import boto3
import pandas as pd
import pytest
from moto import mock_aws

from driftguard.adapters.storage import LocalFSStorage, R2Storage

pytestmark = pytest.mark.unit


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="driftguard")
        yield client


@pytest.fixture(params=["local", "r2"])
def storage(request, tmp_path):
    if request.param == "local":
        yield LocalFSStorage(str(tmp_path / "store"))
    else:
        s3 = request.getfixturevalue("s3")
        yield R2Storage("driftguard", prefix="data/", client=s3)


def test_bytes_roundtrip(storage):
    storage.write_bytes("a.bin", b"hello")
    assert storage.read_bytes("a.bin") == b"hello"
    assert storage.exists("a.bin")
    assert not storage.exists("nope.bin")


def test_missing_key_raises_file_not_found(storage):
    with pytest.raises(FileNotFoundError):
        storage.read_bytes("missing.bin")


def test_nested_keys_and_list(storage):
    storage.write_bytes("batches/b2.parquet", b"2")
    storage.write_bytes("batches/b1.parquet", b"1")
    storage.write_bytes("reference.parquet", b"r")
    assert storage.list("batches/") == ["batches/b1.parquet", "batches/b2.parquet"]
    assert "reference.parquet" in storage.list()


def test_json_roundtrip(storage):
    storage.write_json("active_model.json", {"active_version": "v1", "score": 0.9})
    assert storage.read_json("active_model.json") == {"active_version": "v1", "score": 0.9}


def test_parquet_roundtrip(storage):
    df = pd.DataFrame({"amount": [1.0, 2.0], "channel": ["web", "atm"]})
    storage.write_parquet("ref.parquet", df)
    pd.testing.assert_frame_equal(storage.read_parquet("ref.parquet"), df)


def test_atomic_write_overwrites(storage):
    storage.atomic_write("k", b"v1")
    storage.atomic_write("k", b"v2")
    assert storage.read_bytes("k") == b"v2"


def test_delete(storage):
    storage.write_bytes("k", b"x")
    storage.delete("k")
    assert not storage.exists("k")


def test_local_atomic_write_uses_tmp_then_os_replace(tmp_path, monkeypatch):
    store = LocalFSStorage(str(tmp_path / "s"))
    calls = []
    real_replace = os.replace

    def spy(src, dst):
        calls.append((str(src), str(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    store.atomic_write("model_v2.joblib", b"weights")
    assert calls == [
        (str(tmp_path / "s" / "model_v2.joblib.tmp"), str(tmp_path / "s" / "model_v2.joblib"))
    ]
    assert not (tmp_path / "s" / "model_v2.joblib.tmp").exists()


def test_local_list_hides_tmp_files(tmp_path):
    store = LocalFSStorage(str(tmp_path / "s"))
    store.write_bytes("a", b"1")
    (tmp_path / "s" / "b.tmp").write_bytes(b"partial")
    assert store.list() == ["a"]


def test_r2_prefixes_isolate_namespaces(s3):
    data = R2Storage("driftguard", prefix="data/", client=s3)
    models = R2Storage("driftguard", prefix="models/", client=s3)
    data.write_bytes("x", b"d")
    assert not models.exists("x")
    assert models.list() == []
    assert data.list() == ["x"]
