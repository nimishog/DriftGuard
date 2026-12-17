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
CAPACITY_STEP_SECONDS = 20  # must match STEP_SECONDS in bench/capacity.js


def load(name: str) -> dict[str, Any] | None:
    p = RES / name
    return json.loads(p.read_text()) if p.exists() else None


def main() -> int:
    ev, k6, nn = load("results.json"), load("k6_summary.json"), load("noisy_neighbor.json")
    cloud, cap = load("cloud.json"), load("capacity_summary.json")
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
        out["detection"] = {"fpr": det["fpr"], "fpr_ci95": det.get("fpr_ci95"), "seeds": det.get("runs"),
                            "windows": det.get("clean_windows"), "ks_ms": det["ks_compute_ms"]["mean"],
                            "detect_rate_1sigma": one_sigma["detection_rate_first_window"] if one_sigma else None}
        out["recovery"]["acc_post_ci95"] = rec.get("ci95", {}).get("challenger_acc_post")
        out["recovery"]["acc_drift_ci95"] = rec.get("ci95", {}).get("champion_acc_post")
        out["recovery"]["seeds"] = rec.get("runs")
        strategies = {}
        for key, sec in (ev.get("strategies") or {}).items():
            if not sec:
                continue
            strategies[key] = {
                "dataset": sec["dataset"], "windows": sec["windows"], "seeds": sec.get("seeds"),
                "rows": [{"strategy": r["strategy"], "accuracy": round(r["accuracy"], 4),
                          "ci95": [round(x, 4) for x in r["ci95"]], "retrains": r["retrains"],
                          "promotions": r["promotions"]} for r in sec["rows"]],
            }
        out["strategies"] = strategies
        if ev.get("mttr") and ev["mttr"].get("phases_s"):
            out["mttr_s"] = round(ev["mttr"]["phases_s"]["total"]["mean"], 2)
    if cloud:
        rec_c = cloud["recovery"]["phases_s"]
        out["cloud"] = {
            "region": cloud.get("region"), "runs": cloud["recovery"]["completed"],
            "recovery_s": round(rec_c["total"]["mean"], 1) if "total" in rec_c else None,
            "runner_s": round(rec_c["runner_boot"]["mean"] + rec_c["train_validate"]["mean"], 1) if "runner_boot" in rec_c else None,
            "detect_dispatch_s": round(rec_c["detection"]["mean"] + rec_c["dispatch"]["mean"], 2) if "dispatch" in rec_c else None,
            "swap_s": round(rec_c["hot_swap"]["mean"], 2) if "hot_swap" in rec_c else None,
            "cold_start_s": round(cloud["cold_start"]["mean_s"], 1),
            "warm_client_p50_ms": round(cloud["warm"]["client_p50_ms"], 1),
            "warm_server_p50_ms": round(cloud["warm"]["server_p50_ms"], 3),
        }
    if cap:
        steps = []
        for name, m in cap["metrics"].items():
            if name.startswith("http_req_duration{step:"):
                rps = int(name.split(":")[1].rstrip("}"))
                failed = cap["metrics"].get(f"http_req_failed{{step:{rps}}}", {}).get("value", 0.0)
                dropped = cap["metrics"].get(f"dropped_iterations{{step:{rps}}}", {}).get("count", 0)
                reqs = cap["metrics"].get(f"http_reqs{{step:{rps}}}", {})
                steps.append({"target_rps": rps, "achieved_rps": round(reqs.get("count", 0) / CAPACITY_STEP_SECONDS, 1),
                              "p99_ms": round(m["p(99)"], 2), "p95_ms": round(m["p(95)"], 2),
                              "failed_rate": failed, "dropped": int(dropped)})
        steps.sort(key=lambda x: x["target_rps"])
        # capacity = highest step where it AND every lower step pass (no cherry-picking a lucky step)
        max_rps = None
        for x in steps:
            if x["failed_rate"] == 0 and x["dropped"] == 0 and x["p99_ms"] < 10:
                max_rps = x["target_rps"]
            else:
                break
        out["capacity"] = {"max_rps": max_rps, "criterion": "0 errors, 0 dropped, p99 < 10 ms at this and every lower step",
                           "throughput_ceiling_rps": max((x["achieved_rps"] for x in steps), default=None),
                           "steps": steps}
    if nn:
        out["noisy_neighbor"] = {"idle_p95_ms": nn["idle"]["p95_ms"], "training_p95_ms": nn["training"]["p95_ms"]}
    (ROOT / "frontend/src/data/benchmarks.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
