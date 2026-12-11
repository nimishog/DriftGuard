"""Standalone simulator: python -m services.simulator --mode severe --n 400"""

import argparse
import json
import os
import time

from services.simulator.simulator import HttpSimClient, run_batch


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default=os.environ.get("DRIFTGUARD_API_URL", "http://serving-api:8000"))
    ap.add_argument("--mode", default="normal", choices=["normal", "moderate", "severe"])
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--mean-shift", type=float)
    ap.add_argument("--var-scale", type=float)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--loop", type=float, default=0, help="repeat every N seconds")
    a = ap.parse_args()
    client = HttpSimClient(a.api)
    while True:
        res = run_batch(client, mode=a.mode, n=a.n, mean_shift=a.mean_shift, var_scale=a.var_scale, seed=a.seed)
        print(json.dumps(res.to_dict()), flush=True)
        if not a.loop:
            return 0
        time.sleep(a.loop)


if __name__ == "__main__":
    raise SystemExit(main())
