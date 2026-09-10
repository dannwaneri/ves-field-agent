"""Turn messy, free-form VES field notes into the same structured rows
parse_ves_csv already validates - a real, load-bearing Strands call,
not narration.

Field workers don't always submit clean CSV: notes come in as rough
prose, inconsistent units, irregular tables. This is a genuine
unstructured-extraction problem, the same shape as Perk Pilot's email
parsing - and unlike summarize_report.py (which only narrates an
already-decided result), this step's output actually determines what
gets interpreted.

Requirement 6 still holds: the model never validates or decides
anything here. It only proposes structured rows; every row is then run
through parse_ves_csv's real, unchanged validation (positive spacings,
MN/2 < AB/2, positive resistivity, >=4 points per station) exactly like
a human-typed CSV would be. A hallucinated or malformed row gets
rejected the same way a bad CSV row does - the LLM's output is never
trusted directly.
"""
from __future__ import annotations

from strands import Agent, tool
from strands.models import BedrockModel

from ves_agent.tools.parse_readings import ParseResult, parse_ves_csv

MODEL_ID = "us.anthropic.claude-haiku-4-5-20251001-v1:0"

SYSTEM_PROMPT = """You read messy, free-form VES (Vertical Electrical
Sounding) field notes - handwritten-style, inconsistent formatting,
sometimes rough tables, sometimes prose - and extract every individual
electrode-spacing measurement they contain.

Each measurement needs exactly these fields:
- station_id: the station name/label as written in the notes
- region: the site/region name as written in the notes
- ab2_m: AB/2 electrode half-spacing, in metres
- mn2_m: MN/2 electrode half-spacing, in metres (always smaller than AB/2)
- apparent_resistivity_ohm_m: the measured apparent resistivity, in ohm-metres

Never invent a measurement that isn't in the notes, and never guess a
missing value - omit that row instead. If the notes use a different
unit (e.g. cm instead of m), convert it correctly. Call submit_readings
exactly once with every row you can confidently extract."""


def _rows_to_csv_lines(rows: list[dict]) -> str:
    header = "station_id,region,ab2_m,mn2_m,apparent_resistivity_ohm_m"
    lines = [header]
    for row in rows:
        lines.append(
            f"{row.get('station_id', '')},{row.get('region', '')},"
            f"{row.get('ab2_m', '')},{row.get('mn2_m', '')},"
            f"{row.get('apparent_resistivity_ohm_m', '')}"
        )
    return "\n".join(lines)


def _build_agent_and_tool() -> tuple[Agent, list[dict]]:
    """Fresh Agent + closure-scoped tool per call - avoids shared
    mutable module state across concurrent requests, at the cost of
    reusing the agent object (cheap relative to the real network call)."""
    captured_rows: list[dict] = []

    @tool
    def submit_readings(rows: list[dict]) -> str:
        """Submit every electrode-spacing measurement extracted from
        the field notes, as a list of objects each with station_id,
        region, ab2_m, mn2_m, apparent_resistivity_ohm_m.

        These rows are NOT trusted directly - they're independently
        re-validated by the same deterministic parser used for typed
        CSV input, so malformed or out-of-range values still get
        rejected downstream rather than silently accepted.
        """
        captured_rows.clear()
        captured_rows.extend(rows)
        return f"received {len(rows)} candidate rows - will be independently validated, not trusted as-is"

    model = BedrockModel(model_id=MODEL_ID, region_name="us-east-1")
    agent = Agent(model=model, system_prompt=SYSTEM_PROMPT, tools=[submit_readings])
    return agent, captured_rows


def parse_field_notes(notes_text: str) -> ParseResult:
    """Extract structured readings from free-form field notes, then run
    them through the SAME real validation parse_ves_csv already applies
    to typed CSV - the LLM proposes structure, it never bypasses
    validation."""
    agent, captured_rows = _build_agent_and_tool()
    agent(f"Extract every measurement from these field notes:\n\n{notes_text}")
    return parse_ves_csv(_rows_to_csv_lines(captured_rows))


async def parse_field_notes_stream(notes_text: str):
    """Same extraction as parse_field_notes(), but yields real
    token-by-token events (tool call start/args, final text) for a live
    demo surface - mirrors perk_pilot's /ingest-stream pattern. Yields
    plain dicts; the caller decides how to transport them (e.g. SSE)."""
    agent, captured_rows = _build_agent_and_tool()
    seen_tool_names: dict[str, str] = {}
    seen_input_len: dict[str, int] = {}

    async for event in agent.stream_async(f"Extract every measurement from these field notes:\n\n{notes_text}"):
        tool_use = event.get("current_tool_use")
        if tool_use:
            tool_id = tool_use.get("toolUseId")
            name = tool_use.get("name")
            if tool_id and tool_id not in seen_tool_names:
                seen_tool_names[tool_id] = name
                seen_input_len[tool_id] = 0
                yield {"type": "tool_start", "name": name}
            full_input = tool_use.get("input", "") or ""
            prev_len = seen_input_len.get(tool_id, 0)
            if len(full_input) > prev_len:
                yield {"type": "tool_input_delta", "delta": full_input[prev_len:]}
                seen_input_len[tool_id] = len(full_input)
            continue

        if "data" in event and event["data"]:
            yield {"type": "text_delta", "delta": event["data"]}

    # yield the extracted CSV text (not a live ParseResult object) so a
    # caller can run the real deterministic pipeline on it afterward
    # without re-invoking the LLM - re-parsing a plain string is cheap
    # and keeps this generator's output fully JSON-serializable for SSE
    csv_text = _rows_to_csv_lines(captured_rows)
    parsed = parse_ves_csv(csv_text)
    yield {
        "type": "parsed",
        "stations_found": len(parsed.readings),
        "rows_rejected": parsed.rejected_rows,
        "station_ids": [r.station_id for r in parsed.readings],
        "csv_text": csv_text,
    }
