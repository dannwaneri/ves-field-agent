"""Telegram escalation notification and Approve/Reject handling.

Split deliberately into pure functions (message text, keyboard, callback
parsing, decision construction - all testable with no network) and one
thin function that actually calls the Telegram Bot API. No Recona
source was available to copy from (see docs/data_provenance.md-style
note in the repo history) - this is built fresh from the spec's
description of the pattern: escalate -> notify -> approve/reject ->
feed back into draft_siting_report, never bypassing that gate.

Sending a real message requires a bot token (from @BotFather) and a
chat id - neither is available in this environment. Everything except
the actual HTTP call is validated without them; `send_escalation` is
real, deployable code, just untested against a live bot yet.
"""
from __future__ import annotations

import httpx

from ves_agent.agent.escalation_gate import GateDecision
from ves_agent.tools.draft_report import ReviewerDecision
from ves_agent.tools.flag_risk import RiskAssessment
from ves_agent.tools.interpret_layers import LayerInterpretation

TELEGRAM_API_BASE = "https://api.telegram.org"


def build_escalation_message(
    interp: LayerInterpretation, risk: RiskAssessment, gate: GateDecision
) -> str:
    """Human-readable message for an escalated case: the ambiguous
    reading and its candidate interpretation, per Task 6 acceptance
    criterion 1. Telegram HTML parse mode.
    """
    lines = [
        f"<b>VES escalation - {interp.station_id}</b> ({interp.region})",
        "",
        f"Curve type: <b>{interp.curve_type}</b> | Confidence: {interp.confidence}",
        f"Layers: {interp.layer_count} | chi2: {interp.chi2}"
        + (" (ambiguous layer count)" if interp.layer_count_ambiguous else ""),
        "",
        "<b>Candidate interpretation:</b>",
    ]
    for i, (rho, thk) in enumerate(
        zip(interp.resistivities_ohm_m, interp.thicknesses_m + [None]), start=1
    ):
        depth = interp.depths_m[i - 1] if i - 1 < len(interp.depths_m) else None
        thk_str = f"{thk}m thick" if thk is not None else "half-space"
        depth_str = f", to {depth}m" if depth is not None else ""
        lines.append(f"  Layer {i}: {rho} ohm-m, {thk_str}{depth_str}")

    if risk.has_risk:
        lines.append("")
        lines.append("<b>Risk flags:</b>")
        for f in risk.flags:
            lines.append(f"  [{f.severity}] {f.signature} - {f.reason}")

    lines.append("")
    lines.append(f"<i>Escalated because: {gate.reason}</i>")
    return "\n".join(lines)


def build_approve_reject_keyboard(station_id: str) -> dict:
    """Telegram inline keyboard markup. callback_data carries the
    action and station id so `parse_callback_data` can recover both -
    kept short since Telegram caps callback_data at 64 bytes.
    """
    return {
        "inline_keyboard": [
            [
                {"text": "Approve", "callback_data": f"approve:{station_id}"},
                {"text": "Reject", "callback_data": f"reject:{station_id}"},
            ]
        ]
    }


def parse_callback_data(callback_data: str) -> tuple[str, str]:
    """('approve'|'reject', station_id) from a Telegram callback_query.data."""
    action, _, station_id = callback_data.partition(":")
    if action not in ("approve", "reject") or not station_id:
        raise ValueError(f"unrecognized callback_data: {callback_data!r}")
    return action, station_id


def build_reviewer_decision(
    callback_data: str, reviewer_id: str, note: str = ""
) -> ReviewerDecision:
    """Turn a parsed Telegram button tap into the ReviewerDecision type
    Task 5's draft_siting_report expects - the tap never touches
    draft_siting_report directly, it goes through this same shape.
    """
    action, station_id = parse_callback_data(callback_data)
    return ReviewerDecision(reviewer_id=reviewer_id, approved=(action == "approve"), note=note)


def send_escalation(
    interp: LayerInterpretation,
    risk: RiskAssessment,
    gate: GateDecision,
    bot_token: str,
    chat_id: str,
) -> httpx.Response:
    """Actually send the escalation to Telegram. Real network call -
    needs a real bot token and chat id, neither fabricated here.
    """
    text = build_escalation_message(interp, risk, gate)
    keyboard = build_approve_reject_keyboard(interp.station_id)
    return httpx.post(
        f"{TELEGRAM_API_BASE}/bot{bot_token}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": keyboard,
        },
        timeout=10.0,
    )
