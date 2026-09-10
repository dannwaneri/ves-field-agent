"""Plain-language narration of an already-filed Report, for the driller
or NGO field worker who actually has to act on it - not a geophysicist.

This is the only place a Strands Agent runs in this codebase, and
deliberately so: everything upstream (parsing, inversion, risk
flagging, the escalation gate, report filing) stays plain deterministic
code per Requirement 6 ("enforced in code, not left to the model's
judgment"). The agent here never decides anything - it only receives a
Report that has ALREADY been filed (auto_file, or an escalated case a
human already approved) and puts it into words. It cannot change the
gate decision, the risk flags, or any number in the report; it has no
tools and no ability to act, only to narrate a result that already
exists.
"""
from __future__ import annotations

from strands import Agent
from strands.models import BedrockModel

from ves_agent.tools.draft_report import Report

MODEL_ID = "us.anthropic.claude-haiku-4-5-20251001-v1:0"

SYSTEM_PROMPT = """You explain a completed VES (Vertical Electrical
Sounding) groundwater siting report to a borehole driller or NGO field
worker - someone who needs to act on it, not a geophysicist.

You will be given the report's final, already-decided fields: curve
type, layer count, resistivities, depths, confidence, any risk flags,
and whether a human reviewed it. These are FINAL - never suggest a
different interpretation, never second-guess the confidence or risk
flags, never recommend re-siting unless a risk flag is already present
in what you were given.

Write 3-5 plain sentences:
1. What the ground looks like at this station in plain terms (e.g.
   "a resistive layer near the surface over a more conductive layer
   below" rather than curve-type jargon alone - you can name the curve
   type, but always explain what it means).
2. The practical takeaway: roughly how deep the promising water-bearing
   layer sits, if one is identifiable from the resistivity/depth data.
3. State the confidence plainly (e.g. "high confidence" vs "this was
   flagged for human review before filing" - never invent a confidence
   qualifier not implied by the number and human_reviewed flag you were
   given).
4. Name any risk flags in plain language (e.g. what "leachate_risk"
   practically means for someone about to site a borehole here) - only
   if flags are present.

No hedging disclaimers beyond what's in the data itself, no restating
raw numbers without explaining them, no geophysics jargon left
untranslated.
"""


def build_summarizer_agent() -> Agent:
    model = BedrockModel(model_id=MODEL_ID, region_name="us-east-1")
    return Agent(model=model, system_prompt=SYSTEM_PROMPT, tools=[])


_agent: Agent | None = None


def _get_agent() -> Agent:
    global _agent
    if _agent is None:
        _agent = build_summarizer_agent()
    return _agent


def _report_prompt(report: Report) -> str:
    facts = (
        f"station_id: {report.station_id}\n"
        f"region: {report.region}\n"
        f"curve_type: {report.curve_type}\n"
        f"layer_count: {report.layer_count}\n"
        f"resistivities_ohm_m: {report.resistivities_ohm_m}\n"
        f"thicknesses_m: {report.thicknesses_m}\n"
        f"depths_m: {report.depths_m}\n"
        f"confidence: {report.confidence}\n"
        f"risk_flag_signatures: {report.risk_flag_signatures}\n"
        f"human_reviewed: {report.human_reviewed}\n"
        f"gate_reason: {report.gate_reason}\n"
    )
    return f"Explain this filed report:\n\n{facts}"


def summarize_report(report: Report) -> str:
    """Narrate an already-filed Report in plain language. Call only
    after draft_siting_report() has produced a real Report - never for
    a PendingReview or ReSurveyFlag, which have no filed result yet to
    narrate.
    """
    agent = _get_agent()
    result = agent(_report_prompt(report))
    content = result.to_dict()["message"]["content"]
    return "".join(block.get("text", "") for block in content)


async def summarize_report_stream(report: Report):
    """Same call as summarize_report(), but yields real token-by-token
    text deltas as they stream from Bedrock - for a live demo surface
    that shows the one LLM call in this codebase actually happening,
    not just its finished result."""
    agent = _get_agent()
    async for event in agent.stream_async(_report_prompt(report)):
        if "data" in event and event["data"]:
            yield event["data"]
