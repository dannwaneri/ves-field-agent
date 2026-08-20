"""Report drafting - the only place a siting/contamination report gets
produced, and only after the escalation gate has resolved one way or
another (spec Requirement 6 / API contract for draft_siting_report).

Three real outcomes, matching Task 5's acceptance criteria exactly:
  1. auto_file gate decision  -> Report, human_reviewed=False
  2. escalate + reviewer approves -> Report, human_reviewed=True
  3. escalate + reviewer rejects  -> no Report, ReSurveyFlag instead

A fourth state - escalate + no reviewer decision yet - returns a
PendingReview, not an error and not a report. The spec describes this
as "cannot be called directly on an unresolved escalated case"; this
implementation satisfies that by construction (no code path here
produces a Report without either an auto_file gate decision or an
explicit reviewer approval) rather than by raising an exception, since
the natural workflow is: call this once to register the escalated case
for review (Task 6 sends it to Telegram), then call it again once a
ReviewerDecision exists. Raising instead would make that two-step flow
awkward for no real safety benefit - either way, nothing gets filed
without going through the gate and, for escalated cases, a human.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from ves_agent.agent.escalation_gate import GateDecision
from ves_agent.tools.flag_risk import RiskAssessment
from ves_agent.tools.interpret_layers import LayerInterpretation


@dataclass
class ReviewerDecision:
    reviewer_id: str
    approved: bool
    note: str = ""
    decided_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class Report:
    station_id: str
    region: str
    curve_type: str
    layer_count: int
    resistivities_ohm_m: list[float]
    thicknesses_m: list[float]
    depths_m: list[float]
    confidence: float
    risk_flag_signatures: list[str]
    human_reviewed: bool
    reviewer_id: str | None
    gate_reason: str
    filed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class PendingReview:
    station_id: str
    reason: str
    risk_flag_signatures: list[str]
    escalated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ReSurveyFlag:
    station_id: str
    reason: str
    rejected_by: str
    rejected_at: str


def draft_siting_report(
    interp: LayerInterpretation,
    risk: RiskAssessment,
    gate: GateDecision,
    reviewer_decision: ReviewerDecision | None = None,
) -> Report | PendingReview | ReSurveyFlag:
    """Produce the outcome for one station, strictly gated.

    No code path here can produce a filed Report except through
    gate.decision == "auto_file", or an escalated case with an
    explicit approving ReviewerDecision.
    """
    if gate.token is None:
        raise ValueError(
            f"station {gate.station_id}: no gate token - GateDecision must come from "
            "evaluate_gate(), not be constructed directly"
        )
    if gate.station_id != interp.station_id:
        raise ValueError(
            f"gate is for station {gate.station_id}, interpretation is for {interp.station_id} - "
            "refusing to file a report against the wrong station's gate decision"
        )

    def _make_report(human_reviewed: bool, reviewer_id: str | None) -> Report:
        return Report(
            station_id=interp.station_id,
            region=interp.region,
            curve_type=interp.curve_type,
            layer_count=interp.layer_count,
            resistivities_ohm_m=interp.resistivities_ohm_m,
            thicknesses_m=interp.thicknesses_m,
            depths_m=interp.depths_m,
            confidence=interp.confidence,
            risk_flag_signatures=[f.signature for f in risk.flags],
            human_reviewed=human_reviewed,
            reviewer_id=reviewer_id,
            gate_reason=gate.reason,
        )

    if gate.decision == "auto_file":
        return _make_report(human_reviewed=False, reviewer_id=None)

    # gate.decision == "escalate" from here on
    if reviewer_decision is None:
        return PendingReview(
            station_id=interp.station_id,
            reason=gate.reason,
            risk_flag_signatures=gate.risk_flag_signatures,
        )

    if not reviewer_decision.approved:
        return ReSurveyFlag(
            station_id=interp.station_id,
            reason=reviewer_decision.note or "reviewer rejected without a note",
            rejected_by=reviewer_decision.reviewer_id,
            rejected_at=reviewer_decision.decided_at,
        )

    return _make_report(human_reviewed=True, reviewer_id=reviewer_decision.reviewer_id)
