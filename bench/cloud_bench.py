"""Cloud benchmark against the deployed serverless stack (AWS Lambda + Upstash + GitHub Actions).

* warm latency  — sequential POST /predict from this machine (client round trip incl. network)
                  plus the server-side inference time the API reports
* cold start    — forces a fresh Lambda execution environment (config touch) and times the first
                  request
* recovery      — N severe-drift injections: detection → trainer dispatch → GitHub Actions runner
                  boot + training → promotion → hot-swap, from pipeline event timestamps

Each recovery run starts from v1 (rollback) after the cooldown; the stack is left on v1.
Reads DRIFTGUARD_API_URL / DRIFTGUARD_ADMIN_KEY from the environment or deploy/.env.deploy.

    uv run python bench/cloud_bench.py --runs 5 --cold 3 --out bench/results
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = {"amount": 120.0, "tenure": 30.0, "velocity": 6.0, "balance": 1800.0, "channel": "web", "hour": 13}


def load_env() -> None:
    f = ROOT / "deploy" / ".env.deploy"
    if f.exists():
        for line in f.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def pct(xs: list[float], q: float) -> float:
    return float(np.percentile(xs, q))


def warm_latency(c: httpx.Client, n: int) -> dict[str, Any]:
    for _ in range(5):
        c.post("/predict", json=PAYLOAD)
    client_ms, server_ms = [], []
    for _ in range(n):
        t = time.perf_counter()
        r = c.post("/predict", json=PAYLOAD)
        client_ms.append((time.perf_counter() - t) * 1000)
        server_ms.append(r.json()["latency_ms"])
    return {"n": n, "client_p50_ms": pct(client_ms, 50), "client_p95_ms": pct(client_ms, 95),
            "client_p99_ms": pct(client_ms, 99), "server_p50_ms": pct(server_ms, 50),
            "server_p99_ms": pct(server_ms, 99)}


def cold_starts(c: httpx.Client, n: int, fn: str) -> dict[str, Any]:
    times = []
    for i in range(n):
        subprocess.run(["aws", "lambda", "update-function-configuration", "--function-name", fn,
                        "--description", f"cold-start benchmark {int(time.time())}-{i}"],
                       check=True, capture_output=True)
        subprocess.run(["aws", "lambda", "wait", "function-updated-v2", "--function-name", fn],
                       check=True, capture_output=True)
        t = time.perf_counter()
        c.get("/health/status", timeout=90)
        times.append(time.perf_counter() - t)
        print(f"cold start {i + 1}/{n}: {times[-1]:.1f}s", flush=True)
    return {"n": n, "mean_s": float(np.mean(times)), "min_s": float(min(times)), "max_s": float(max(times))}


def events_since(c: httpx.Client, t0: float) -> dict[str, float]:
    """First occurrence of each event type, anchored at this run's simulation_started so stray
    events from earlier traffic (e.g. the warm-latency requests) can never be picked up."""
    r = c.get("/events/stream", params={"last_id": "0", "limit": 2000, "timeout": 0.5}, timeout=60)
    evs = [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:")]
    starts = [e["ts"] for e in evs if e["type"] == "simulation_started" and e["ts"] >= t0]
    if not starts:
        return {}
    anchor = min(starts)
    first: dict[str, float] = {}
    for e in evs:
        if e["ts"] >= anchor and e["type"] not in first:
            first[e["type"]] = e["ts"]
    return first


def ensure_v1(c: httpx.Client, key: str) -> None:
    s = c.get("/health/status").json()
    if s["model_version"] != "v1":
        c.post("/internal/rollback", json={"version": "v1"}, headers={"X-DriftGuard-Key": key}).raise_for_status()
    remaining = c.get("/health/status").json()["cooldown_remaining"]
    time.sleep(remaining + 3)


def recovery(c: httpx.Client, key: str, runs: int, timeout: float) -> dict[str, Any]:
    phases: dict[str, list[float]] = {k: [] for k in
                                      ("detection", "dispatch", "runner_boot", "train_validate", "hot_swap", "total")}
    failures = []
    for i in range(runs):
        ensure_v1(c, key)
        t0 = time.time()
        r = c.post("/simulate/batch", json={"mode": "severe", "n": 400, "seed": 500 + i},
                   headers={"X-DriftGuard-Key": key}, timeout=90)
        r.raise_for_status()
        ev: dict[str, float] = {}
        deadline = time.time() + timeout
        while time.time() < deadline:
            ev = events_since(c, t0 - 5)
            if "model_reloaded" in ev or "training_failed" in ev or "challenger_rejected" in ev:
                break
            time.sleep(3)
        need = ("simulation_started", "drift_detected", "trainer_spawned", "training_started",
                "challenger_promoted", "model_reloaded")
        if not all(k in ev for k in need):
            failures.append({"run": i, "seen": sorted(ev)})
            print(f"run {i + 1}: incomplete {sorted(ev)}", flush=True)
            continue
        s = ev["simulation_started"]
        phases["detection"].append(ev["drift_detected"] - s)
        phases["dispatch"].append(ev["trainer_spawned"] - ev["drift_detected"])
        phases["runner_boot"].append(ev["training_started"] - ev["trainer_spawned"])
        phases["train_validate"].append(ev["challenger_promoted"] - ev["training_started"])
        phases["hot_swap"].append(ev["model_reloaded"] - ev["challenger_promoted"])
        phases["total"].append(ev["model_reloaded"] - s)
        print(f"run {i + 1}/{runs}: recovered in {phases['total'][-1]:.1f}s", flush=True)
    ensure_v1(c, key)
    return {
        "runs": runs, "completed": len(phases["total"]), "failures": failures,
        "phases_s": {k: {"mean": float(np.mean(v)), "p50": pct(v, 50), "min": float(min(v)), "max": float(max(v))}
                     for k, v in phases.items() if v},
    }


def main() -> int:
    load_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default=os.environ.get("DRIFTGUARD_API_URL"))
    ap.add_argument("--function", default="driftguard-api")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--cold", type=int, default=3)
    ap.add_argument("--warm", type=int, default=200)
    ap.add_argument("--timeout", type=float, default=420)
    ap.add_argument("--out", default=str(ROOT / "bench" / "results"))
    a = ap.parse_args()
    key = os.environ["DRIFTGUARD_ADMIN_KEY"]
    with httpx.Client(base_url=a.api.rstrip("/"), timeout=60) as c:
        c.get("/health/status", timeout=90)  # wake it up
        res = {
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "region": os.environ.get("AWS_REGION") or subprocess.run(
                ["aws", "configure", "get", "region"], capture_output=True, text=True).stdout.strip(),
            "cold_start": cold_starts(c, a.cold, a.function),
            "warm": warm_latency(c, a.warm),
            "recovery": recovery(c, key, a.runs, a.timeout),
        }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "cloud.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "recovery"} | {"recovery": res["recovery"]["phases_s"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
