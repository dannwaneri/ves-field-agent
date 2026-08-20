"""Persists escalated-but-not-yet-reviewed cases between invocations.

A real gap this closes: a case escalates in one Runtime invocation
(the CSV submission), and a reviewer taps Approve/Reject in a
*separate* invocation later (the Telegram webhook callback). Without
persisting the original interpretation/risk/gate somewhere, the
second invocation would have nothing to apply the decision to -
recomputing from scratch isn't just wasteful, it also means "the
report" and "the thing the reviewer approved" might silently diverge
if inputs changed in between. Same local-JSON-now/AgentCore-Memory-
in-production pattern as memory_store.py.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from ves_agent.agent.escalation_gate import GateDecision
from ves_agent.tools.flag_risk import RiskAssessment, RiskFlag
from ves_agent.tools.interpret_layers import LayerInterpretation

STORE_PATH = Path(__file__).resolve().parents[3] / "data" / "pending_cases.json"


def _load() -> dict:
    if not STORE_PATH.exists():
        return {}
    return json.loads(STORE_PATH.read_text(encoding="utf-8"))


def _save(data: dict) -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STORE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def save_pending(interp: LayerInterpretation, risk: RiskAssessment, gate: GateDecision) -> None:
    data = _load()
    data[interp.station_id] = {
        "interp": asdict(interp),
        "risk": asdict(risk),
        "gate": asdict(gate),
    }
    _save(data)


def load_pending(station_id: str) -> tuple[LayerInterpretation, RiskAssessment, GateDecision] | None:
    data = _load()
    record = data.get(station_id)
    if record is None:
        return None
    interp = LayerInterpretation(**record["interp"])
    risk = RiskAssessment(
        station_id=record["risk"]["station_id"],
        flags=[RiskFlag(**f) for f in record["risk"]["flags"]],
        region_history_checked=record["risk"].get("region_history_checked", 0),
    )
    gate = GateDecision(**record["gate"])
    return interp, risk, gate


def clear_pending(station_id: str) -> None:
    data = _load()
    data.pop(station_id, None)
    _save(data)
