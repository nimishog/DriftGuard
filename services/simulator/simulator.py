"""Traffic & Drift Simulator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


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


def resolve_params(mode: str, mean_shift: float | None = None, var_scale: float | None = None) -> dict[str, Any]:
    """Merge MODE_PRESETS[mode] with explicit overrides -> {mean_shift, var_scale, regime}."""
    raise NotImplementedError


class HttpSimClient:
    def __init__(self, base_url: str, http: Any = None) -> None:
        raise NotImplementedError

    def predict(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def feedback(self, items: list[dict[str, Any]]) -> Any:
        raise NotImplementedError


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
    raise NotImplementedError
