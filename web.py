"""Minimal FastAPI wrapper around the real, deployed-shape entrypoint
(`app.py`'s `process_reading_csv` / `process_reviewer_callback`), for a
live, demo-recordable API - same pattern as Perk Pilot's Swagger UI demo
(a real POST through /docs, not a mockup). Not the AgentCore Runtime
deployment itself; this is purely for producing a live, screen-recordable
demo surface locally.

Run: uvicorn web:app --port 8421
Then open http://localhost:8421/docs
"""
from __future__ import annotations

import sys

# Same Windows cp1252 fix needed in Perk Pilot's web.py - Strands'
# callback handler prints streamed characters straight to stdout, which
# crashes under uvicorn's console encoding and 500s every real agent call.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app import process_field_notes, process_reading_csv, process_reviewer_callback
from ves_agent.agent.pending_store import clear_pending, load_pending
from ves_agent.agent.telegram_review import build_reviewer_decision
from ves_agent.tools.draft_report import Report, draft_siting_report
from ves_agent.tools.parse_field_notes import parse_field_notes_stream
from ves_agent.tools.summarize_report import summarize_report_stream

app = FastAPI(
    title="VES Field Interpretation Agent",
    description="Turns raw VES geophysics readings into a groundwater siting report, "
    "escalating to a human geologist only when a reading is ambiguous or risky.",
)


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


class SubmitRequest(BaseModel):
    csv_text: str


class ReviewerCallbackRequest(BaseModel):
    callback_data: str  # "approve:<station_id>" or "reject:<station_id>"
    reviewer_id: str = "geo-daniel"
    note: str = ""


class FieldNotesRequest(BaseModel):
    field_notes: str


@app.post("/submit", summary="Submit raw VES readings (CSV) for one or more stations")
def submit(req: SubmitRequest):
    """Runs the real deterministic pipeline: parse -> pyGIMLi inversion
    -> risk flagging -> escalation gate -> report (or hold for human
    review). No LLM call anywhere in this path."""
    return process_reading_csv(req.csv_text)


@app.post("/submit-notes", summary="Submit messy free-form VES field notes (not CSV)")
def submit_notes(req: FieldNotesRequest):
    """A Strands agent extracts structured readings from free-form text
    first (parse_field_notes.py) - genuinely load-bearing, not
    narration: what it extracts determines what gets interpreted. Every
    extracted row is still independently re-validated by the same
    deterministic parser the CSV path uses before anything downstream
    trusts it."""
    return process_field_notes(req.field_notes)


async def _field_notes_events(notes_text: str):
    """Live token-by-token trace of the real extraction call, then the
    same deterministic pipeline result the sync endpoint returns -
    computed from the extracted CSV text the stream already produced,
    never by re-invoking the LLM a second time."""
    from ves_agent.tools.parse_readings import parse_ves_csv
    from app import process_parsed_readings

    async for evt in parse_field_notes_stream(notes_text):
        yield _sse(evt)
        if evt["type"] == "parsed":
            parsed = parse_ves_csv(evt["csv_text"])
            result = process_parsed_readings(parsed)
            yield _sse({"type": "pipeline_result", "result": result})
    yield _sse({"type": "done"})


@app.post("/submit-notes-stream", summary="Live-streamed version of /submit-notes")
async def submit_notes_stream(req: FieldNotesRequest):
    return StreamingResponse(_field_notes_events(req.field_notes), media_type="text/event-stream")


@app.post("/reviewer-callback", summary="Apply a reviewer's Approve/Reject decision")
def reviewer_callback(req: ReviewerCallbackRequest):
    """Same shape a Telegram button tap would produce (see
    telegram_review.py) - approving files the report (and narrates it),
    rejecting flags the station for re-survey instead."""
    return process_reviewer_callback(req.callback_data, req.reviewer_id, req.note)


async def _reviewer_callback_events(callback_data: str, reviewer_id: str, note: str):
    """Same real orchestration as process_reviewer_callback in app.py,
    reshaped to emit the deterministic fields immediately and then the
    one real Strands call's text token by token - so a demo viewer sees
    the actual LLM call happening, not just its finished result."""
    decision = build_reviewer_decision(callback_data, reviewer_id, note)
    station_id = callback_data.split(":", 1)[1] if ":" in callback_data else callback_data

    pending = load_pending(station_id)
    if pending is None:
        yield _sse({"type": "error", "message": f"no pending case found for station {station_id}"})
        return

    interp, risk, gate = pending
    outcome = draft_siting_report(interp, risk, gate, decision)
    clear_pending(station_id)

    if not isinstance(outcome, Report):
        yield _sse({"type": "not_filed", "outcome_type": type(outcome).__name__})
        return

    yield _sse({
        "type": "filed",
        "station_id": outcome.station_id,
        "curve_type": outcome.curve_type,
        "confidence": outcome.confidence,
        "risk_flag_signatures": outcome.risk_flag_signatures,
        "human_reviewed": outcome.human_reviewed,
        "gate_reason": outcome.gate_reason,
    })

    async for delta in summarize_report_stream(outcome):
        yield _sse({"type": "text_delta", "delta": delta})

    yield _sse({"type": "done"})


@app.post("/reviewer-callback-stream", summary="Live-streamed version of /reviewer-callback")
async def reviewer_callback_stream(req: ReviewerCallbackRequest):
    return StreamingResponse(
        _reviewer_callback_events(req.callback_data, req.reviewer_id, req.note),
        media_type="text/event-stream",
    )


@app.get("/demo", summary="Live demo page (not part of the API - for the hackathon demo video)")
def demo_page():
    return FileResponse(Path(__file__).parent / "static" / "demo.html")
