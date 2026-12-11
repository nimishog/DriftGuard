"""Benchmark harness contract: reproducible JSON + Markdown for the README."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.bench
ROOT = Path(__file__).resolve().parents[2]


def test_offline_sweep_writes_json_and_markdown(tmp_path):
    subprocess.run(
        [sys.executable, "bench/eval_pipeline.py", "--offline", "--runs", "3", "--quick", "--out", str(tmp_path)],
        cwd=ROOT, check=True, timeout=300,
    )
    res = json.loads((tmp_path / "results.json").read_text())
    det = res["detection"]
    assert 0.0 <= det["fpr"] <= 1.0
    shifts = {p["shift_sigma"] for p in det["per_shift"]}
    assert {0.2, 0.5, 1.0} <= shifts
    for p in det["per_shift"]:
        assert {"detection_rate", "time_to_detect_samples", "time_to_detect_windows"} <= set(p)
    assert {"mean", "p95"} <= set(det["ks_compute_ms"])
    rec = res["recovery"]
    assert rec["champion_f1_pre"] > rec["champion_f1_post"]
    assert rec["challenger_f1_post"] > rec["champion_f1_post"]
    assert "mttr" in res  # null offline, populated with --live
    md = (tmp_path / "results.md").read_text()
    for header in ["Shift (σ)", "False Positive Rate", "F1", "MTTR"]:
        assert header in md


@pytest.mark.skipif(shutil.which("k6") is None, reason="k6 not installed")
def test_k6_script_declares_zero_failure_threshold():
    out = subprocess.run(["k6", "inspect", "bench/hotswap_load.js"], cwd=ROOT, capture_output=True, text=True, check=True)
    cfg = json.loads(out.stdout)
    th = cfg["thresholds"]
    assert "rate==0" in json.dumps(th["http_req_failed"])
    assert "p(99)" in json.dumps(th["http_req_duration"])
    executors = {s["executor"] for s in cfg["scenarios"].values()}
    assert "constant-arrival-rate" in executors
