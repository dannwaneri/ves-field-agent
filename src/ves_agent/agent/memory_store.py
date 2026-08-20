"""Region history: store completed interpretations per region, retrieve
prior interpretations for comparison during flag_risk (Requirement 8).

Local JSON-backed for now, same reasoning as perk-pilot's store.py:
swap for Amazon Bedrock AgentCore Memory in production behind this same
save/get interface - `save_interpretation` / `get_region_history` are
the two calls that matter, and neither leaks anything about the
storage backend to callers.

Region is a human-assigned label (interp.region), not derived from
lat/long clustering - a v1 assumption already noted in the spec.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from ves_agent.tools.interpret_layers import LayerInterpretation

STORE_PATH = Path(__file__).resolve().parents[3] / "data" / "region_history.json"


def _load() -> dict[str, list[dict]]:
    if not STORE_PATH.exists():
        return {}
    return json.loads(STORE_PATH.read_text(encoding="utf-8"))


def _save(data: dict[str, list[dict]]) -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STORE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def save_interpretation(interp: LayerInterpretation) -> None:
    data = _load()
    data.setdefault(interp.region, []).append(asdict(interp))
    _save(data)


def get_region_history(
    region: str, exclude_station_id: str | None = None
) -> list[LayerInterpretation]:
    """Prior interpretations for a region, oldest first. Returns an
    empty list for a region with no history - callers must not treat
    that as an error (acceptance criterion 2)."""
    data = _load()
    records = data.get(region, [])
    return [
        LayerInterpretation(**r)
        for r in records
        if exclude_station_id is None or r["station_id"] != exclude_station_id
    ]
