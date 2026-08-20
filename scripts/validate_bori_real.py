"""Validate curve classification + risk flagging + escalation gate
against the real, transcribed Bori dataset (already-inverted layers -
this does NOT exercise our own inversion step, see data_provenance.md).
"""
import json
from pathlib import Path

from ves_agent.agent.escalation_gate import evaluate_gate, require_gate_decision
from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import LayerInterpretation, _classify_curve_type

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "real" / "bori_ves_stations.json"


def build_interpretation(station: dict) -> LayerInterpretation:
    res = station["resistivities_ohm_m"]
    curve_type = _classify_curve_type(res)
    # No chi2/ambiguity info available for already-inverted paper data -
    # treat as maximally confident on the fit itself (RMS is low, real
    # field-accepted models), confidence here reflects classification
    # clarity only, not our own model-selection process.
    confidence = 1.0 if curve_type != "unclassified" else 0.4
    return LayerInterpretation(
        station_id=station["station_id"],
        region="Bori",
        curve_type=curve_type,
        layer_count=len(res),
        thicknesses_m=station["thicknesses_m"],
        resistivities_ohm_m=res,
        depths_m=station["depths_m"] + [None],
        confidence=confidence,
        chi2=float("nan"),  # not applicable - this is the paper's own accepted inversion
        layer_count_ambiguous=False,
        ambiguity_score=0.0,
        fit_quality_note=f"from published IPI2Win inversion, RMS={station['rms_percent']}%",
    )


def main():
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    auto_filed, escalated = 0, 0

    for station in data["stations"]:
        interp = build_interpretation(station)
        risk = flag_risk(interp)
        gate = evaluate_gate(interp, risk)

        print(f"\n=== {interp.station_id} ===")
        print(f"  curve_type={interp.curve_type} confidence={interp.confidence} RMS={station['rms_percent']}%")
        if risk.has_risk:
            for f in risk.flags:
                print(f"  [RISK:{f.severity}] {f.signature} - {f.reason}")
        print(f"  GATE: {gate.decision} - {gate.reason}")

        if gate.decision == "auto_file":
            auto_filed += 1
            require_gate_decision(gate)  # must not raise
        else:
            escalated += 1
            try:
                require_gate_decision(gate)
                print("  !! ERROR: guard should have raised for an escalated case")
            except ValueError:
                pass  # expected - escalated cases are correctly blocked from filing

    print(f"\n{auto_filed} auto-filed, {escalated} escalated, {len(data['stations'])} total")

    # Enforcement check: a hand-built GateDecision (no token) must be rejected
    from ves_agent.agent.escalation_gate import GateDecision
    fake = GateDecision(
        station_id="FAKE", decision="auto_file", reason="forged", confidence=1.0,
        confidence_threshold=0.6, risk_flag_count=0, risk_flag_signatures=[],
        curve_type="A", layer_count_ambiguous=False, evaluated_at="now",
    )
    try:
        require_gate_decision(fake)
        print("!! ERROR: guard should have rejected a hand-built decision with no token")
    except ValueError as e:
        print(f"\nEnforcement check passed - hand-built decision correctly rejected: {e}")


if __name__ == "__main__":
    main()
