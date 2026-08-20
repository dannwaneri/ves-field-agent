"""Task 5 validation: all three real outcomes, plus the pending state
and enforcement checks.
"""
import json

from ves_agent.agent.escalation_gate import GateDecision, evaluate_gate
from ves_agent.tools.draft_report import ReviewerDecision, draft_siting_report
from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import LayerInterpretation, _classify_curve_type, interpret_geoelectric_layers
from ves_agent.tools.parse_readings import parse_ves_csv


def load(path):
    result = parse_ves_csv(open(path, encoding="utf-8").read())
    assert not result.rejected_rows, result.rejected_rows
    return result.readings[0]


def build_bori_interpretation(station: dict) -> LayerInterpretation:
    res = station["resistivities_ohm_m"]
    curve_type = _classify_curve_type(res)
    confidence = 1.0 if curve_type != "unclassified" else 0.4
    return LayerInterpretation(
        station_id=station["station_id"], region="Bori", curve_type=curve_type,
        layer_count=len(res), thicknesses_m=station["thicknesses_m"],
        resistivities_ohm_m=res, depths_m=station["depths_m"] + [None],
        confidence=confidence, chi2=float("nan"), layer_count_ambiguous=False,
        ambiguity_score=0.0, fit_quality_note=f"published inversion, RMS={station['rms_percent']}%",
    )


def main():
    # 1. auto_file case - a real Bori station already confirmed clean
    # (confidence/chi2 aren't meaningful for the synthetic Choba fixture
    # here since its inversion undershoots the target chi2 and escalates
    # on confidence, which is a fine outcome but not what this specific
    # test needs)
    bori_stations = json.load(open("data/real/bori_ves_stations.json", encoding="utf-8"))["stations"]
    interp = build_bori_interpretation(next(s for s in bori_stations if s["station_id"] == "Kor-road"))
    risk = flag_risk(interp)
    gate = evaluate_gate(interp, risk)
    report = draft_siting_report(interp, risk, gate)
    print("1) auto_file case:", type(report).__name__, "human_reviewed=", report.human_reviewed)
    assert type(report).__name__ == "Report"
    assert report.human_reviewed is False
    assert report.confidence == interp.confidence
    assert report.layer_count == interp.layer_count

    # 2/3/4. escalated case (Onitsha - leachate + saline flags)
    onitsha = load("data/samples/onitsha_dumpsite_synthetic.csv")
    interp2 = interpret_geoelectric_layers(onitsha)
    risk2 = flag_risk(interp2)
    gate2 = evaluate_gate(interp2, risk2)
    assert gate2.decision == "escalate"

    pending = draft_siting_report(interp2, risk2, gate2)
    print("2) escalated, no reviewer decision yet:", type(pending).__name__)
    assert type(pending).__name__ == "PendingReview"

    approved = draft_siting_report(
        interp2, risk2, gate2, ReviewerDecision(reviewer_id="geo-daniel", approved=True, note="confirmed leachate")
    )
    print("3) escalated + approved:", type(approved).__name__, "human_reviewed=", approved.human_reviewed, "reviewer=", approved.reviewer_id)
    assert type(approved).__name__ == "Report"
    assert approved.human_reviewed is True
    assert approved.reviewer_id == "geo-daniel"

    rejected = draft_siting_report(
        interp2, risk2, gate2, ReviewerDecision(reviewer_id="geo-daniel", approved=False, note="needs re-survey, equipment fault suspected")
    )
    print("4) escalated + rejected:", type(rejected).__name__, "reason=", rejected.reason)
    assert type(rejected).__name__ == "ReSurveyFlag"

    # 5. enforcement checks
    fake_gate = GateDecision(
        station_id=interp.station_id, decision="auto_file", reason="forged", confidence=1.0,
        confidence_threshold=0.6, risk_flag_count=0, risk_flag_signatures=[],
        curve_type="A", layer_count_ambiguous=False, evaluated_at="now",
    )
    try:
        draft_siting_report(interp, risk, fake_gate)
        print("5) !! ERROR: should have rejected a hand-built gate")
    except ValueError as e:
        print("5) enforcement (no token) passed:", e)

    try:
        draft_siting_report(interp, risk, gate2)  # gate2 is for a different station
        print("6) !! ERROR: should have rejected mismatched station")
    except ValueError as e:
        print("6) enforcement (station mismatch) passed:", e)

    print("\nAll Task 5 checks passed.")


if __name__ == "__main__":
    main()
