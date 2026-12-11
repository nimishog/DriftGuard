"""Collect benchmark outputs into frontend/src/data/benchmarks.json (landing page) and
bench/results/SUMMARY.md (README).

Inputs (any may be missing): bench/results/results.json, k6_summary.json, noisy_neighbor.json
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "bench" / "results"


def load(name: str) -> dict[str, Any] | None:
    p = RES / name
    return json.loads(p.read_text()) if p.exists() else None


def main() -> int:
    ev, k6, nn = load("results.json"), load("k6_summary.json"), load("noisy_neighbor.json")
    out: dict[str, Any] = json.loads((ROOT / "frontend/src/data/benchmarks.json").read_text())
    out["generated_at"] = time.strftime("%Y-%m-%d")
    if k6:
        m = k6["metrics"]
        reqs = m["http_reqs"]["count"]
        out["hotswap"] = {
            "failed_rate": m["http_req_failed"]["value"],
            "rps": round(m["http_reqs"]["rate"]),
            "total_requests": reqs,
            "p95_ms": round(m["http_req_duration"]["p(95)"], 2),
            "p99_ms": round(m["http_req_duration"]["p(99)"], 2),
            "served_v1": m.get("served_by_v1", {}).get("count"),
            "served_v2": m.get("served_by_v2", {}).get("count"),
        }
    if ev:
        rec, det = ev["recovery"], ev["detection"]
        out["recovery"] = {
            "acc_pre": rec["champion_acc_pre"], "acc_drift": rec["champion_acc_post"], "acc_post": rec["challenger_acc_post"],
            "f1_pre": rec["champion_f1_pre"], "f1_drift": rec["champion_f1_post"], "f1_post": rec["challenger_f1_post"],
        }
        one_sigma = next((p for p in det["per_shift"] if p["shift_sigma"] == 1.0), None)
        out["detection"] = {"fpr": det["fpr"], "ks_ms": det["ks_compute_ms"]["mean"],
                            "detect_rate_1sigma": one_sigma["detection_rate_first_window"] if one_sigma else None}
        if ev.get("mttr") and ev["mttr"].get("phases_s"):
            out["mttr_s"] = round(ev["mttr"]["phases_s"]["total"]["mean"], 2)
    if nn:
        out["noisy_neighbor"] = {"idle_p95_ms": nn["idle"]["p95_ms"], "training_p95_ms": nn["training"]["p95_ms"]}
    (ROOT / "frontend/src/data/benchmarks.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
