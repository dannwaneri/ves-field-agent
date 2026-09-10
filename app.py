"""AgentCore Runtime entrypoint (Task 8) with OTEL tracing (Task 9).

Design decision worth stating explicitly: the escalation gate and
report drafting are NOT exposed as agent tools the model could call,
skip, or be prompted around. Requirement 6 says that logic must be
"enforced in code, not left to the model's judgment alone" - so
interpret -> flag_risk -> region history -> gate -> draft_report always
runs as plain deterministic orchestration code (process_parsed_readings
below), regardless of which of the two input paths feeds it. The
csv_text path has zero LLM involvement anywhere. The field_notes path
does call a Strands agent, but only to extract structured rows from
free-form text (parse_field_notes.py) - that output is independently
re-validated by the same deterministic parser the csv_text path uses,
never trusted directly, so the actual siting decision is still made by
code the model cannot talk its way around.

Observability (Task 9): AgentCore's auto-instrumentation (ADOT, see
requirements.txt) traces Strands/boto3 calls automatically once
deployed - it has no visibility into this module's own plain Python
function calls, though, since none of the decision path runs through
Strands or boto3. Requirement 9 ("every decision has a visible
reason") is specifically about *this* code's reasoning - the gate
decision, the risk flags, the confidence - so it needs its own spans,
added explicitly below, not inherited from auto-instrumentation.

Three entrypoint paths, routed by payload shape (AgentCore Runtime
serves one entrypoint handler; see module-level ROUTING note):
  - {"csv_text": "..."}                          -> submit new readings (typed CSV)
  - {"field_notes": "..."}                       -> submit new readings (free-form text)
  - {"reviewer_callback_data": "...", "reviewer_id": "..."} -> reviewer tap
"""
from __future__ import annotations

from bedrock_agentcore import BedrockAgentCoreApp
from opentelemetry import trace

from ves_agent.agent.escalation_gate import evaluate_gate
from ves_agent.agent.memory_store import get_region_history, save_interpretation
from ves_agent.agent.pending_store import clear_pending, load_pending, save_pending
from ves_agent.agent.telegram_review import build_escalation_message, build_reviewer_decision
from ves_agent.tools.draft_report import Report, draft_siting_report
from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import interpret_geoelectric_layers
from ves_agent.tools.parse_field_notes import parse_field_notes
from ves_agent.tools.parse_readings import ParseResult, parse_ves_csv
from ves_agent.tools.summarize_report import summarize_report

app = BedrockAgentCoreApp()
tracer = trace.get_tracer("ves_field_agent")


def process_parsed_readings(parsed: ParseResult) -> dict:
    """The deterministic core: already-parsed readings in, one result
    per station out. No LLM call in this function at all (Requirement
    6) - whether `parsed` came from typed CSV or from the field-notes
    extractor upstream, everything from here on is identical,
    deterministic code. Each station's result is independently
    retrievable after the fact (acceptance criterion 2) since it's a
    plain returned dict, not state held only in a chat session.
    """
    with tracer.start_as_current_span("process_parsed_readings") as batch_span:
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
                if isinstance(outcome, Report):
                    # Only ever narrates an already-filed report - see
                    # summarize_report.py's own docstring for why this
                    # is deliberately non-authoritative, unlike the
                    # field-notes extraction upstream of this function.
                    with tracer.start_as_current_span("summarize_report"):
                        station_result["plain_summary"] = summarize_report(outcome)
                results.append(station_result)

        return {
            "stations_processed": len(parsed.readings),
            "rows_rejected": parsed.rejected_rows,
            "results": results,
        }


def process_reading_csv(csv_text: str) -> dict:
    """Typed-CSV entrypoint - no LLM call in this path at all."""
    return process_parsed_readings(parse_ves_csv(csv_text))


def process_field_notes(notes_text: str) -> dict:
    """Free-form field-notes entrypoint. The one place a Strands agent
    determines what gets interpreted, not just narrates a result - see
    parse_field_notes.py's own docstring for why this is still
    Requirement-6-safe (every extracted row is independently
    re-validated by the same deterministic parser typed CSV goes
    through; nothing the model proposes is trusted directly).
    """
    with tracer.start_as_current_span("parse_field_notes") as span:
        parsed = parse_field_notes(notes_text)
        span.set_attribute("ves.stations_found", len(parsed.readings))
        span.set_attribute("ves.rows_rejected", len(parsed.rejected_rows))
    return process_parsed_readings(parsed)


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

        result = {
            "station_id": station_id,
            "outcome_type": type(outcome).__name__,
            "reviewer_id": reviewer_id,
            "approved": decision.approved,
        }
        if isinstance(outcome, Report):
            with tracer.start_as_current_span("summarize_report"):
                result["plain_summary"] = summarize_report(outcome)
        return result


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

    if "field_notes" in payload:
        notes_text = payload.get("field_notes", "")
        if not notes_text.strip():
            yield {"error": "'field_notes' must be non-empty"}
            return
        yield process_field_notes(notes_text)
        return

    csv_text = payload.get("csv_text", "")
    if not csv_text.strip():
        yield {"error": "payload must include non-empty 'csv_text', 'field_notes', or 'reviewer_callback_data'"}
        return
    yield process_reading_csv(csv_text)


if __name__ == "__main__":
    app.run()
