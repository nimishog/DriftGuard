"""DriftGuard drift-sweep & recovery benchmark harness.

Offline (no stack needed, fully reproducible from seeds):
  * Detection quality — false-positive rate on clean windows; detection rate and
    time-to-detect for controlled covariate shifts of 0.2σ / 0.5σ / 1.0σ.
  * KS/PSI compute time per 200-sample window.
  * Accuracy recovery — stale Champion vs auto-trained Challenger on post-drift data,
    using exactly the trainer's recipe (80/20 holdout, baseline capped at 10% weight).

Live (``--live``, against ``make up``): repeated severe-drift injections on a freshly
seeded stack, measuring the wall-clock MTTR breakdown from pipeline event timestamps:
detection -> spawn -> retrain+validate -> hot-swap.

Outputs ``results.json`` and ``results.md`` (README-ready tables) in ``--out``.

    uv run python bench/eval_pipeline.py --offline --runs 20 --out bench/results
    uv run python bench/eval_pipeline.py --live --runs 10 --out bench/results
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sklearn.model_selection import train_test_split  # noqa: E402

from bench.strategies import compare_elec2, compare_synthetic, mean_ci, wilson  # noqa: E402
from driftguard import oracle  # noqa: E402
from driftguard.drift import DriftConfig, evaluate_window  # noqa: E402
from driftguard.modeling import score_model, train_model  # noqa: E402
from driftguard.schemas import FEATURE_COLUMNS  # noqa: E402

warnings.filterwarnings("ignore")
WINDOW = 200
SHIFTS = (0.2, 0.5, 1.0)


def pct(xs: list[float], q: float) -> float:
    return float(np.percentile(xs, q)) if xs else float("nan")


# ----------------------------------------------------------------- offline
def detection_sweep(runs: int, windows_per_run: int, max_windows: int, seed: int) -> dict[str, Any]:
    cfg = DriftConfig()
    clean_breaches, clean_total, compute_ms = 0, 0, []
    per_shift: dict[float, dict[str, list]] = {s: {"detected": [], "ttd": []} for s in SHIFTS}
    for r in range(runs):
        ref = oracle.generate(1000, seed=seed + 10_000 + r)[list(FEATURE_COLUMNS)]
        for w in range(windows_per_run):
            rep = evaluate_window(ref, oracle.generate(WINDOW, seed=seed + 20_000 + r * 1000 + w), cfg)
            clean_breaches += rep.any_breach
            clean_total += 1
            compute_ms.append(rep.compute_ms)
        for s in SHIFTS:
            ttd = None
            for w in range(max_windows):
                win = oracle.generate(WINDOW, mean_shift=s, seed=seed + 30_000 + r * 1000 + w + int(s * 100))
                rep = evaluate_window(ref, win, cfg)
                compute_ms.append(rep.compute_ms)
                if rep.any_breach:
                    ttd = w + 1
                    break
            per_shift[s]["detected"].append(ttd is not None)
            if ttd is not None:
                per_shift[s]["ttd"].append(ttd)
    def first(v: dict) -> int:
        return sum(1 for t in v["ttd"] if t == 1)

    return {
        "fpr": clean_breaches / clean_total,
        "fpr_ci95": list(wilson(clean_breaches, clean_total)[1:]),
        "runs": runs,
        "clean_windows": clean_total,
        "alpha_family": cfg.ks_pvalue_threshold,
        "ks_threshold_per_feature": cfg.ks_feature_threshold,
        "per_shift": [
            {
                "shift_sigma": s,
                "detection_rate": float(np.mean(v["detected"])),
                "detection_rate_ci95": list(wilson(sum(v["detected"]), len(v["detected"]))[1:]),
                "first_window_ci95": list(wilson(first(v), len(v["detected"]))[1:]),
                "detection_rate_first_window": float(np.mean([t == 1 for t in v["ttd"]] + [False] * (len(v["detected"]) - len(v["ttd"])))),
                "time_to_detect_windows": float(np.mean(v["ttd"])) if v["ttd"] else None,
                "time_to_detect_samples": float(np.mean(v["ttd"]) * WINDOW) if v["ttd"] else None,
                "max_windows": max_windows,
            }
            for s, v in per_shift.items()
        ],
        "ks_compute_ms": {"mean": float(np.mean(compute_ms)), "p95": pct(compute_ms, 95), "n": len(compute_ms)},
    }


def recovery(runs: int, seed: int) -> dict[str, Any]:
    base = oracle.generate(4000, seed=seed)
    champion = train_model(base)
    pre, post_ch, post_cl = [], [], []
    for r in range(runs):
        normal_test = oracle.generate(2000, seed=seed + 40_000 + r)
        severe_test = oracle.generate_mode(2000, "severe", seed=seed + 50_000 + r)
        window = oracle.generate_mode(WINDOW, "severe", seed=seed + 60_000 + r)
        tr, _ho = train_test_split(window, test_size=0.2, random_state=0, stratify=window["label"])
        w = np.r_[np.ones(len(tr)), np.full(len(base), 0.10 * len(tr) / len(base))]
        challenger = train_model(pd.concat([tr, base], ignore_index=True), sample_weight=w)
        pre.append(score_model(champion, normal_test))
        post_ch.append(score_model(champion, severe_test))
        post_cl.append(score_model(challenger, severe_test))

    def avg(rows: list[dict[str, float]], k: str) -> float:
        return float(np.mean([x[k] for x in rows]))

    def ci(rows: list[dict[str, float]], k: str) -> list[float]:
        return list(mean_ci([x[k] for x in rows])[1:])

    return {
        "ci95": {
            "champion_acc_pre": ci(pre, "accuracy"), "champion_acc_post": ci(post_ch, "accuracy"),
            "challenger_acc_post": ci(post_cl, "accuracy"), "champion_f1_post": ci(post_ch, "f1"),
            "challenger_f1_post": ci(post_cl, "f1"),
        },
        "champion_f1_pre": avg(pre, "f1"),
        "champion_acc_pre": avg(pre, "accuracy"),
        "champion_f1_post": avg(post_ch, "f1"),
        "champion_acc_post": avg(post_ch, "accuracy"),
        "challenger_f1_post": avg(post_cl, "f1"),
        "challenger_acc_post": avg(post_cl, "accuracy"),
        "runs": runs,
        "window_size": WINDOW,
    }


# -------------------------------------------------------------------- live
def _compose() -> list[str]:
    plugin = subprocess.run(["docker", "compose", "version"], capture_output=True).returncode == 0
    return (["docker", "compose"] if plugin else ["docker-compose"]) + ["-f", "docker-compose.yml"]


def _events(api: str) -> list[dict[str, Any]]:
    import httpx

    r = httpx.get(f"{api}/events/stream", params={"last_id": "0", "limit": 5000, "timeout": 0.5}, timeout=30)
    return [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:")]


def _wait_healthy(api: str, timeout: float = 90) -> None:
    import httpx

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(f"{api}/health/status", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError("serving API not healthy")


def live_mttr(api: str, runs: int, seed: int) -> dict[str, Any]:
    import httpx

    compose = _compose()
    phases: dict[str, list[float]] = {k: [] for k in ("detection", "spawn", "retrain_validate", "hot_swap", "total")}
    f1_pre, f1_post_new = [], []
    for r in range(runs):
        subprocess.run([*compose, "exec", "-T", "redis", "redis-cli", "FLUSHALL"], cwd=ROOT, check=True, capture_output=True)
        subprocess.run([*compose, "run", "--rm", "init", "python", "-m", "services.bootstrap.seed", "--force"],
                       cwd=ROOT, check=True, capture_output=True)
        subprocess.run([*compose, "restart", "serving-api", "monitor"], cwd=ROOT, check=True, capture_output=True)
        _wait_healthy(api)
        time.sleep(1.0)
        with httpx.Client(base_url=api, timeout=30) as c:
            test = oracle.generate_mode(300, "severe", seed=seed + 70_000 + r)
            # exactly one clean, *labelled* window so measurement traffic never trips the detector
            normal = oracle.generate(WINDOW, seed=seed + 80_000 + r)

            def acc_f1(df: pd.DataFrame, label: bool = True) -> float:
                rows = df[list(FEATURE_COLUMNS)].to_dict("records")
                resps = [c.post("/predict", json={**row, "hour": int(row["hour"])}).json() for row in rows]
                if label:
                    c.post("/feedback", json={"items": [{"request_id": x["request_id"], "label": int(y)}
                                                        for x, y in zip(resps, df["label"], strict=True)]})
                preds = np.array([x["prediction"] for x in resps])
                y = df["label"].to_numpy()
                tp, fp, fn = np.sum((preds == 1) & (y == 1)), np.sum((preds == 1) & (y == 0)), np.sum((preds == 0) & (y == 1))
                return float(2 * tp / max(1, 2 * tp + fp + fn))

            f1_pre.append(acc_f1(normal))
            assert c.post("/simulate/batch", json={"mode": "severe", "n": 400, "seed": seed + r}).status_code == 202
            deadline = time.time() + 180
            evs: dict[str, float] = {}
            while time.time() < deadline:
                for e in _events(api):
                    evs.setdefault(e["type"], e["ts"])
                if "model_reloaded" in evs and "simulation_started" in evs:
                    break
                time.sleep(0.5)
            else:
                print(f"run {r}: timed out waiting for hot-swap; events={sorted(evs)}", file=sys.stderr)
                continue
            t0 = evs["simulation_started"]
            phases["detection"].append(evs["drift_detected"] - t0)
            phases["spawn"].append(evs["training_started"] - evs["drift_detected"])
            phases["retrain_validate"].append(evs["challenger_promoted"] - evs["training_started"])
            phases["hot_swap"].append(evs["model_reloaded"] - evs["challenger_promoted"])
            phases["total"].append(evs["model_reloaded"] - t0)
            f1_post_new.append(acc_f1(test))
            print(f"run {r + 1}/{runs}: MTTR {phases['total'][-1]:.2f}s", file=sys.stderr)
    return {
        "runs": len(phases["total"]),
        "phases_s": {k: {"mean": float(np.mean(v)), "p50": pct(v, 50), "p95": pct(v, 95)} for k, v in phases.items() if v},
        "live_f1": {
            "champion_pre": float(np.mean(f1_pre)) if f1_pre else None,
            "challenger_post": float(np.mean(f1_post_new)) if f1_post_new else None,
        },
    }


# ----------------------------------------------------------------- report
def to_markdown(res: dict[str, Any]) -> str:
    d, rec, mttr = res["detection"], res["recovery"], res.get("mttr")
    lines = [
        "## Detection quality",
        "",
        f"Family-wise α = {d['alpha_family']} (Bonferroni: p < {d['ks_threshold_per_feature']:.4f} per KS feature), "
        f"PSI alert ≥ 0.25, window = {WINDOW} samples.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| False Positive Rate (clean windows) | {d['fpr'] * 100:.1f}% (95% CI {_pct(d.get('fpr_ci95'))}) of {d['clean_windows']} windows, {d.get('runs', '?')} seeds |",
        f"| Drift tests per window (6 features) | {d['ks_compute_ms']['mean']:.1f} ms mean · {d['ks_compute_ms']['p95']:.1f} ms p95 |",
        "",
        "| Shift (σ) | Detected (95% CI) | In 1st window (95% CI) | Time-to-detect (windows) | Time-to-detect (samples) |",
        "|---|---|---|---|---|",
    ]
    for p in d["per_shift"]:
        ttd_w = "—" if p["time_to_detect_windows"] is None else f"{p['time_to_detect_windows']:.2f}"
        ttd_s = "—" if p["time_to_detect_samples"] is None else f"{p['time_to_detect_samples']:.0f}"
        lines.append(f"| {p['shift_sigma']} | {p['detection_rate'] * 100:.0f}% ({_pct(p.get('detection_rate_ci95'), 0)}) | "
                     f"{p['detection_rate_first_window'] * 100:.0f}% ({_pct(p.get('first_window_ci95'), 0)}) | {ttd_w} | {ttd_s} |")
    lines += [
        "",
        "## Accuracy recovery (concept drift)",
        "",
        f"Mean over {rec['runs']} seeds, 95% CI in brackets.",
        "",
        "| Model | Data | F1 | Accuracy |",
        "|---|---|---|---|",
        f"| Champion v1 | pre-drift | {rec['champion_f1_pre']:.3f} | {rec['champion_acc_pre']:.3f} {_ci(rec, 'champion_acc_pre')} |",
        f"| Champion v1 (stale) | post-drift | {rec['champion_f1_post']:.3f} {_ci(rec, 'champion_f1_post')} | "
        f"{rec['champion_acc_post']:.3f} {_ci(rec, 'champion_acc_post')} |",
        f"| Challenger (auto-retrained on {WINDOW}-sample window) | post-drift | "
        f"{rec['challenger_f1_post']:.3f} {_ci(rec, 'challenger_f1_post')} | {rec['challenger_acc_post']:.3f} {_ci(rec, 'challenger_acc_post')} |",
        "",
        "## End-to-end recovery (MTTR)",
        "",
    ]
    if mttr and mttr.get("phases_s"):
        lines += ["| Phase | Mean (s) | p50 (s) | p95 (s) |", "|---|---|---|---|"]
        names = {"detection": "Drift detection", "spawn": "Lock + Docker spawn", "retrain_validate": "Retrain + validate",
                 "hot_swap": "Hot-swap live", "total": "**Total MTTR**"}
        for k, label in names.items():
            if k in mttr["phases_s"]:
                v = mttr["phases_s"][k]
                lines.append(f"| {label} | {v['mean']:.2f} | {v['p50']:.2f} | {v['p95']:.2f} |")
        lines.append(f"\n_{mttr['runs']} live runs against the docker-compose stack (CPU only)._")
    else:
        lines.append("_MTTR not measured in offline mode. Run with `--live` against `make up`._")
    for key, title in (("synthetic", "Retraining strategies: synthetic regime-shift stream"),
                       ("elec2", "Retraining strategies: ELEC2 (real electricity-price data)")):
        sec = (res.get("strategies") or {}).get(key)
        if not sec:
            continue
        note = (f"{sec['seeds']} seeds × {sec['windows']} windows of {sec['window_size']}; mean prequential accuracy, 95% CI."
                if key == "synthetic" else
                f"{sec['windows']} chronological windows of {sec['window_size']} after a {sec['warmup']}-row warm-up; "
                "95% CI by moving-block bootstrap. *Persistence* predicts the previous label: a strong ELEC2 "
                "baseline driven by label autocorrelation, which feature-based models don't use.")
        lines += ["", f"## {title}", "", note, "",
                  "| Strategy | Accuracy (95% CI) | Training runs | Promoted |", "|---|---|---|---|"]
        for r in sec["rows"]:
            lines.append(f"| {STRATEGY_NAMES.get(r['strategy'], r['strategy'])} | {r['accuracy']:.3f} "
                         f"[{r['ci95'][0]:.3f}, {r['ci95'][1]:.3f}] | {r['retrains']:g} | {r['promotions']:g} |")
    return "\n".join(lines) + "\n"


STRATEGY_NAMES = {
    "persistence": "Persistence (previous label)", "static": "Static model (never retrain)",
    "scheduled-10": "Scheduled (every 10 windows)", "every-window": "Retrain every window",
    "driftguard": "**DriftGuard** (drift-triggered + gate)", "driftguard-cd4": "**DriftGuard**, 4-window cooldown",
}


def _pct(ci: list[float] | None, digits: int = 1) -> str:
    return "n/a" if not ci else f"{ci[0] * 100:.{digits}f}–{ci[1] * 100:.{digits}f}%"


def _ci(rec: dict[str, Any], k: str) -> str:
    c = rec.get("ci95", {}).get(k)
    return f"[{c[0]:.3f}, {c[1]:.3f}]" if c else ""


def _previous(out: str, key: str) -> Any:
    """Keep the last live measurement when re-running only the offline parts."""
    p = Path(out) / "results.json"
    try:
        return json.loads(p.read_text()).get(key) if p.exists() else None
    except (OSError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="statistical benchmarks only (default)")
    mode.add_argument("--live", action="store_true", help="also measure MTTR against the running stack")
    ap.add_argument("--runs", type=int, default=100, help="seeds for the offline statistics")
    ap.add_argument("--live-runs", type=int, default=10, help="live MTTR runs against the stack")
    ap.add_argument("--strategy-seeds", type=int, default=20, help="seeds for the synthetic strategy replay")
    ap.add_argument("--no-elec2", action="store_true", help="skip the ELEC2 replay (needs a one-time OpenML download)")
    ap.add_argument("--data-home", default=str(ROOT / "bench" / "data" / ".openml"))
    ap.add_argument("--quick", action="store_true", help="fewer windows per run (CI)")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--api", default=os.environ.get("DRIFTGUARD_API", "http://localhost:8000"))
    ap.add_argument("--out", default=str(ROOT / "bench" / "results"))
    a = ap.parse_args()

    t = time.time()
    windows = 5 if a.quick else 25
    res: dict[str, Any] = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "config": {"runs": a.runs, "window": WINDOW, "seed": a.seed, "windows_per_run": windows, "live": a.live},
        "detection": detection_sweep(a.runs, windows, max_windows=10, seed=a.seed),
        "recovery": recovery(max(3, a.runs // (4 if a.quick else 1)), seed=a.seed),
        "mttr": live_mttr(a.api, a.live_runs, a.seed) if a.live else _previous(a.out, "mttr"),
        "strategies": {
            "synthetic": compare_synthetic(2 if a.quick else a.strategy_seeds),
            "elec2": None if (a.quick or a.no_elec2) else compare_elec2(a.data_home),
        },
    }
    res["elapsed_s"] = round(time.time() - t, 1)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=2))
    (out / "results.md").write_text(to_markdown(res))
    print(to_markdown(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
