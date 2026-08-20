"""AgentCore Runtime entrypoint (Task 8).

Design decision worth stating explicitly: the escalation gate and
report drafting are NOT exposed as agent tools the model could call,
skip, or be prompted around. Requirement 6 says that logic must be
"enforced in code, not left to the model's judgment alone" - so this
entrypoint runs parse -> interpret -> flag_risk -> region history ->
gate -> draft_report as plain deterministic orchestration code. All of
that is real, testable code with no LLM in the loop at all, which is a
stronger reading of Requirement 6 than routing it through an agent
tool and hoping the model behaves.

Where does the Strands agent fit, then? It's still genuinely useful -
just for the parts that actually need judgment: turning messy,
free-form field notes into the strict CSV format `parse_ves_readings`
expects, and producing a human-readable narrative for whoever's
watching. Both are optional and the deterministic pipeline runs
correctly without them, which is why they're not required for testing
this module locally.
"""
from __future__ import annotations

from bedrock_agentcore import BedrockAgentCoreApp

from ves_agent.agent.escalation_gate import evaluate_gate
from ves_agent.agent.memory_store import get_region_history, save_interpretation
from ves_agent.agent.telegram_review import build_escalation_message
from ves_agent.tools.draft_report import draft_siting_report
from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import interpret_geoelectric_layers
from ves_agent.tools.parse_readings import parse_ves_csv

app = BedrockAgentCoreApp()


def process_reading_csv(csv_text: str) -> dict:
    """The deterministic core: one CSV payload in, one result per
    station out. No LLM call required for this path (Requirement 6).
    Each station's result is independently retrievable after the fact
    (acceptance criterion 2) since it's a plain returned dict, not
    state held only in a chat session.
    """
    parsed = parse_ves_csv(csv_text)
    results = []

    for reading in parsed.readings:
        interp = interpret_geoelectric_layers(reading)
        history = get_region_history(interp.region, exclude_station_id=interp.station_id)
        risk = flag_risk(interp, region_history=history)
        gate = evaluate_gate(interp, risk)
        outcome = draft_siting_report(interp, risk, gate)
        save_interpretation(interp)

        station_result = {
            "station_id": interp.station_id,
            "region": interp.region,
            "curve_type": interp.curve_type,
            "confidence": interp.confidence,
            "gate_decision": gate.decision,
            "gate_reason": gate.reason,
            "outcome_type": type(outcome).__name__,
        }
        if type(outcome).__name__ == "PendingReview":
            station_result["escalation_message"] = build_escalation_message(interp, risk, gate)
        results.append(station_result)

    return {
        "stations_processed": len(parsed.readings),
        "rows_rejected": parsed.rejected_rows,
        "results": results,
    }


@app.entrypoint
async def agent_invocation(payload: dict):
    """Runtime entrypoint. Payload: {"csv_text": "..."}.

    Deliberately synchronous/deterministic under the hood even though
    the handler signature is async (Runtime's requirement, not a
    reflection of needing an LLM in this path) - see module docstring.
    """
    csv_text = payload.get("csv_text", "")
    if not csv_text.strip():
        yield {"error": "payload must include non-empty 'csv_text'"}
        return
    yield process_reading_csv(csv_text)


if __name__ == "__main__":
    app.run()
