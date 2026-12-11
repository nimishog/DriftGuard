"""Traffic & Drift Simulator: streams normal or distribution-shifted traffic, then delayed labels."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from driftguard import oracle
from driftguard.schemas import FEATURE_COLUMNS


class SimClient(Protocol):
    def predict(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    def feedback(self, items: list[dict[str, Any]]) -> Any: ...


@dataclass
class SimResult:
    mode: str
    n: int
    mean_shift: float
    var_scale: float
    regime: str
    sent: int
    errors: int
    accuracy: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_params(mode: str, mean_shift: float | None = None, var_scale: float | None = None) -> dict[str, Any]:
    """Merge MODE_PRESETS[mode] with explicit overrides -> {mean_shift, var_scale, regime}."""
    return oracle.resolve_mode(mode, mean_shift, var_scale)


class HttpSimClient:
    def __init__(self, base_url: str, http: Any = None) -> None:
        import httpx

        self.base_url = base_url.rstrip("/")
        self.http = http or httpx.Client(timeout=10)

    def predict(self, payload: dict[str, Any]) -> dict[str, Any]:
        r = self.http.post(f"{self.base_url}/predict", json=payload)
        r.raise_for_status()
        return r.json()

    def feedback(self, items: list[dict[str, Any]]) -> Any:
        r = self.http.post(f"{self.base_url}/feedback", json={"items": items})
        r.raise_for_status()
        return r.json()


def _payload(row: Any, request_id: str) -> dict[str, Any]:
    p: dict[str, Any] = {c: row[c] for c in FEATURE_COLUMNS}
    for c in ("amount", "tenure", "velocity", "balance"):
        p[c] = round(float(p[c]), 4)
    p["hour"] = int(p["hour"])
    p["channel"] = str(p["channel"])
    p["request_id"] = request_id
    return p


def run_batch(
    client: SimClient,
    *,
    mode: str = "normal",
    n: int = 200,
    mean_shift: float | None = None,
    var_scale: float | None = None,
    seed: int | None = None,
) -> SimResult:
    """Send ``n`` predictions, then the oracle labels as delayed feedback."""
    params = resolve_params(mode, mean_shift, var_scale)
    df = oracle.generate(n, seed=seed, **params)
    batch = uuid.uuid4().hex[:8]
    labels: list[dict[str, Any]] = []
    correct = errors = 0
    for i, (_, row) in enumerate(df.iterrows()):
        rid = f"sim-{batch}-{i}"
        try:
            resp = client.predict(_payload(row, rid))
        except Exception:
            errors += 1
            continue
        y = int(row["label"])
        labels.append({"request_id": rid, "label": y})
        correct += int(resp.get("prediction") == y)
    if labels:
        client.feedback(labels)
    sent = len(labels)
    return SimResult(
        mode=mode, n=n, mean_shift=params["mean_shift"], var_scale=params["var_scale"],
        regime=params["regime"], sent=sent, errors=errors,
        accuracy=correct / sent if sent else None,
    )
