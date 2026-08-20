"""Validate curve classification + risk flagging + escalation gate
against the real, transcribed Etche dataset - and specifically check
our classifier against the paper's OWN independently-assigned curve
types (real ground truth, not something we're guessing at).
"""
import json
from pathlib import Path

from ves_agent.agent.escalation_gate import evaluate_gate
from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import LayerInterpretation, _classify_curve_type

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "real" / "etche_ves_stations.json"


def build_interpretation(station: dict) -> LayerInterpretation:
    res = station["resistivities_ohm_m"]
    curve_type = _classify_curve_type(res)
    confidence = 1.0 if curve_type != "unclassified" else 0.4
    return LayerInterpretation(
        station_id=station["station_id"], region="Etche", curve_type=curve_type,
        layer_count=len(res), thicknesses_m=station["thicknesses_m"],
        resistivities_ohm_m=res, depths_m=station["depths_m"] + [None],
        confidence=confidence, chi2=float("nan"), layer_count_ambiguous=False,
        ambiguity_score=0.0, fit_quality_note="published inversion (ID Interpex)",
    )


def main():
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    matches, mismatches = 0, 0

    for station in data["stations"]:
        interp = build_interpretation(station)
        published_type = station["curve_type"]
        agrees = interp.curve_type == published_type
        matches += agrees
        mismatches += not agrees

        risk = flag_risk(interp)
        gate = evaluate_gate(interp, risk)

        print(f"\n=== {interp.station_id} ===")
        print(f"  published curve_type={published_type}  our curve_type={interp.curve_type}  {'MATCH' if agrees else 'MISMATCH'}")
        if risk.has_risk:
            for f in risk.flags:
                print(f"  [RISK:{f.severity}] {f.signature} - {f.reason}")
        print(f"  GATE: {gate.decision} - {gate.reason}")

    print(f"\n{matches}/{len(data['stations'])} stations: our classifier matches the paper's own curve-type label")
    if mismatches:
        print(f"{mismatches} mismatch(es) - worth investigating, not hand-waved away")


if __name__ == "__main__":
    main()
