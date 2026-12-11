"""Noisy-neighbor isolation: Serving API p95 latency idle vs. while a trainer container runs.

Drives /predict from a small thread pool and buckets each request by whether a
driftguard trainer container (label driftguard.job_id) was alive at that moment.
Writes bench/results/noisy_neighbor.json.

    uv run python bench/noisy_neighbor.py --api http://localhost:8000
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import docker
import httpx
import numpy as np

PAYLOAD = {"amount": 120.0, "tenure": 30.0, "velocity": 6.0, "balance": 1800.0, "channel": "web", "hour": 13}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--idle-seconds", type=float, default=15)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default="bench/results/noisy_neighbor.json")
    a = ap.parse_args()

    dk = docker.from_env()
    training = threading.Event()
    stop = threading.Event()

    def watch() -> None:
        while not stop.is_set():
            alive = dk.containers.list(filters={"label": "driftguard.job_id", "status": "running"})
            training.set() if alive else training.clear()
            time.sleep(0.05)

    samples: dict[str, list[float]] = {"idle": [], "training": []}
    lock = threading.Lock()

    def hammer() -> None:
        with httpx.Client(base_url=a.api, timeout=10) as c:
            while not stop.is_set():
                t = time.perf_counter()
                r = c.post("/predict", json=PAYLOAD)
                ms = (time.perf_counter() - t) * 1000
                if r.status_code == 200:
                    with lock:
                        samples["training" if training.is_set() else "idle"].append(ms)

    threading.Thread(target=watch, daemon=True).start()
    with ThreadPoolExecutor(a.workers) as pool:
        for _ in range(a.workers):
            pool.submit(hammer)
        time.sleep(a.idle_seconds)
        httpx.post(f"{a.api}/simulate/batch", json={"mode": "severe", "n": 400, "seed": 99}, timeout=10)
        deadline = time.time() + 120
        seen = False
        while time.time() < deadline:  # run until a trainer has started and finished
            if training.is_set():
                seen = True
            elif seen:
                break
            time.sleep(0.1)
        time.sleep(1)
        stop.set()

    def summary(xs: list[float]) -> dict[str, float]:
        return {"n": len(xs), "p50_ms": float(np.percentile(xs, 50)) if xs else None,
                "p95_ms": float(np.percentile(xs, 95)) if xs else None,
                "p99_ms": float(np.percentile(xs, 99)) if xs else None}

    res = {"idle": summary(samples["idle"]), "training": summary(samples["training"]),
           "workers": a.workers, "note": "client-side round-trip latency incl. HTTP stack"}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
