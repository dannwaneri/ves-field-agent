"""The confidence-gated escalation decision - enforced in code, not
left to the model's judgment (spec Requirement 6).

This is the one place that decides auto-file vs. escalate. Nothing
downstream (report drafting) is allowed to run without a GateDecision
produced by `evaluate_gate` - see `GateDecision.token`, checked by
`require_gate_decision`.
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ves_agent.tools.flag_risk import RiskAssessment
from ves_agent.tools.interpret_layers import LayerInterpretation

DEFAULT_CONFIDENCE_THRESHOLD = 0.6


@dataclass
class GateDecision:
    station_id: str
    decision: str  # "auto_file" or "escalate"
    reason: str
    confidence: float
    confidence_threshold: float
    risk_flag_count: int
    risk_flag_signatures: list[str]
    curve_type: str
    layer_count_ambiguous: bool
    evaluated_at: str
    # Unset unless produced by evaluate_gate() - downstream code checks
    # for this rather than trusting a hand-built GateDecision, which is
    # the actual enforcement mechanism for Requirement 6.
    token: str | None = field(default=None, repr=False)


def evaluate_gate(
    interp: LayerInterpretation,
    risk: RiskAssessment,
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
) -> GateDecision:
    """Decide auto-file vs. escalate for one interpreted reading.

    Rule (deterministic, not model-judged):
        auto_file  <=>  confidence >= threshold AND no risk flags
        escalate   <=>  everything else
    """
    reasons = []
    if interp.confidence < confidence_threshold:
        reasons.append(
            f"confidence {interp.confidence} below threshold {confidence_threshold}"
        )
    if risk.has_risk:
        sigs = ", ".join(f.signature for f in risk.flags)
        reasons.append(f"{len(risk.flags)} risk flag(s) raised: {sigs}")

    decision = "escalate" if reasons else "auto_file"
    reason = "; ".join(reasons) if reasons else (
        f"confidence {interp.confidence} >= threshold {confidence_threshold}, no risk flags"
    )

    return GateDecision(
        station_id=interp.station_id,
        decision=decision,
        reason=reason,
        confidence=interp.confidence,
        confidence_threshold=confidence_threshold,
        risk_flag_count=len(risk.flags),
        risk_flag_signatures=[f.signature for f in risk.flags],
        curve_type=interp.curve_type,
        layer_count_ambiguous=interp.layer_count_ambiguous,
        evaluated_at=datetime.now(timezone.utc).isoformat(),
        token=secrets.token_hex(8),
    )


def require_gate_decision(gate: GateDecision) -> None:
    """Guard used by downstream steps (report drafting) to enforce that
    a real gate decision exists before anything gets filed.

    Raises if `gate` wasn't produced by `evaluate_gate` (no token) or
    doesn't authorize filing. This is the actual code-level enforcement
    behind Requirement 6 - not a comment, a runtime check.
    """
    if gate.token is None:
        raise ValueError(
            f"station {gate.station_id}: no gate token - GateDecision must come from "
            "evaluate_gate(), not be constructed directly"
        )
    if gate.decision != "auto_file":
        raise ValueError(
            f"station {gate.station_id}: gate decision is '{gate.decision}', not "
            "'auto_file' - cannot file a report without human approval first "
            "(see reviewer approval flow, Task 5/6)"
        )
