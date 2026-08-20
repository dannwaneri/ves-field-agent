"""AgentCore Runtime entrypoint (Task 8) with OTEL tracing (Task 9).

Design decision worth stating explicitly: the escalation gate and
report drafting are NOT exposed as agent tools the model could call,
skip, or be prompted around. Requirement 6 says that logic must be
"enforced in code, not left to the model's judgment alone" - so this
entrypoint runs parse -> interpret -> flag_risk -> region history ->
gate -> draft_report as plain deterministic orchestration code. All of
that is real, testable code with no LLM in the loop at all, which is a
stronger reading of Requirement 6 than routing it through an agent
tool and hoping the model behaves.

Observability (Task 9): AgentCore's auto-instrumentation (ADOT, see
requirements.txt) traces Strands/boto3 calls automatically once
deployed - it has no visibility into this module's own plain Python
function calls, though, since none of the decision path runs through
Strands or boto3. Requirement 9 ("every decision has a visible
reason") is specifically about *this* code's reasoning - the gate
decision, the risk flags, the confidence - so it needs its own spans,
added explicitly below, not inherited from auto-instrumentation.

Two entrypoint paths, routed by payload shape (AgentCore Runtime
serves one entrypoint handler; see module-level ROUTING note):
  - {"csv_text": "..."}                          -> submit new readings
  - {"reviewer_callback_data": "...", "reviewer_id": "..."} -> reviewer tap
"""
from __future__ import annotations

from bedrock_agentcore import BedrockAgentCoreApp
from opentelemetry import trace

from ves_agent.agent.escalation_gate import evaluate_gate
from ves_agent.agent.memory_store import get_region_history, save_interpretation
from ves_agent.agent.pending_store import clear_pending, load_pending, save_pending
from ves_agent.agent.telegram_review import build_escalation_message, build_reviewer_decision
from ves_agent.tools.draft_report import draft_siting_report
from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import interpret_geoelectric_layers
from ves_agent.tools.parse_readings import parse_ves_csv

app = BedrockAgentCoreApp()
tracer = trace.get_tracer("ves_field_agent")


def process_reading_csv(csv_text: str) -> dict:
    """The deterministic core: one CSV payload in, one result per
    station out. No LLM call required for this path (Requirement 6).
    Each station's result is independently retrievable after the fact
    (acceptance criterion 2) since it's a plain returned dict, not
    state held only in a chat session.
    """
    with tracer.start_as_current_span("process_reading_csv") as batch_span:
        parsed = parse_ves_csv(csv_text)
        batch_span.set_attribute("ves.rows_rejected", len(parsed.rejected_rows))
        batch_span.set_attribute("ves.stations_found", len(parsed.readings))
        results = []

        for reading in parsed.readings:
            with tracer.start_as_current_span("station_decision") as span:
                span.set_attribute("ves.station_id", reading.station_id)
                span.set_attribute("ves.region", reading.region)

                interp = interpret_geoelectric_layers(reading)
                span.set_attribute("ves.curve_type", interp.curve_type)
                span.set_attribute("ves.layer_count", interp.layer_count)
                span.set_attribute("ves.confidence", interp.confidence)
                span.set_attribute("ves.layer_count_ambiguous", interp.layer_count_ambiguous)

                history = get_region_history(interp.region, exclude_station_id=interp.station_id)
                span.set_attribute("ves.region_history_count", len(history))

                risk = flag_risk(interp, region_history=history)
                span.set_attribute("ves.risk_flags", [f.signature for f in risk.flags])

                gate = evaluate_gate(interp, risk)
                span.set_attribute("ves.gate_decision", gate.decision)
                span.set_attribute("ves.gate_reason", gate.reason)

                outcome = draft_siting_report(interp, risk, gate)
                span.set_attribute("ves.outcome_type", type(outcome).__name__)

                if type(outcome).__name__ == "PendingReview":
                    save_pending(interp, risk, gate)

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


def process_reviewer_callback(callback_data: str, reviewer_id: str, note: str = "") -> dict:
    """Apply a reviewer's Approve/Reject tap to its pending case
    (Task 9 acceptance criterion 2: the reviewer's decision must show
    up in the trace too, not just the original escalation).
    """
    with tracer.start_as_current_span("reviewer_callback") as span:
        span.set_attribute("ves.reviewer_id", reviewer_id)
        span.set_attribute("ves.callback_data", callback_data)

        decision = build_reviewer_decision(callback_data, reviewer_id, note)
        station_id = callback_data.split(":", 1)[1] if ":" in callback_data else callback_data
        span.set_attribute("ves.station_id", station_id)
        span.set_attribute("ves.reviewer_approved", decision.approved)

        pending = load_pending(station_id)
        if pending is None:
            span.set_attribute("ves.error", "no_pending_case")
            return {"error": f"no pending case found for station {station_id}"}

        interp, risk, gate = pending
        outcome = draft_siting_report(interp, risk, gate, decision)
        span.set_attribute("ves.outcome_type", type(outcome).__name__)
        clear_pending(station_id)

        return {
            "station_id": station_id,
            "outcome_type": type(outcome).__name__,
            "reviewer_id": reviewer_id,
            "approved": decision.approved,
        }


@app.entrypoint
async def agent_invocation(payload: dict):
    """Runtime entrypoint. Routes by payload shape - AgentCore Runtime
    serves a single entrypoint handler over SSE/WebSocket, so both the
    "submit a reading" and "reviewer tapped a button" paths go through
    here rather than as separate registered routes.
    """
    if "reviewer_callback_data" in payload:
        yield process_reviewer_callback(
            payload["reviewer_callback_data"],
            payload.get("reviewer_id", "unknown-reviewer"),
            payload.get("note", ""),
        )
        return

    csv_text = payload.get("csv_text", "")
    if not csv_text.strip():
        yield {"error": "payload must include non-empty 'csv_text' or 'reviewer_callback_data'"}
        return
    yield process_reading_csv(csv_text)


if __name__ == "__main__":
    app.run()
