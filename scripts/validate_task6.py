"""Task 6 validation: message/keyboard construction, callback parsing,
and the full escalate -> notify -> tap -> file loop (Tasks 5+6
together) - everything except the real Telegram HTTP call, which
needs a live bot token we don't have.
"""
from ves_agent.agent.escalation_gate import evaluate_gate
from ves_agent.agent.telegram_review import (
    build_approve_reject_keyboard,
    build_escalation_message,
    build_reviewer_decision,
    parse_callback_data,
)
from ves_agent.tools.draft_report import draft_siting_report
from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import interpret_geoelectric_layers
from ves_agent.tools.parse_readings import parse_ves_csv


def main():
    reading = parse_ves_csv(
        open("data/samples/onitsha_dumpsite_synthetic.csv", encoding="utf-8").read()
    ).readings[0]
    interp = interpret_geoelectric_layers(reading)
    risk = flag_risk(interp)
    gate = evaluate_gate(interp, risk)
    assert gate.decision == "escalate"

    print("=== escalation message ===")
    message = build_escalation_message(interp, risk, gate)
    print(message)
    assert interp.station_id in message
    assert "leachate_contamination" in message

    keyboard = build_approve_reject_keyboard(interp.station_id)
    print("\n=== keyboard ===")
    print(keyboard)
    callback_data_by_action = {
        btn["text"].lower(): btn["callback_data"]
        for btn in keyboard["inline_keyboard"][0]
    }
    assert callback_data_by_action["approve"] == f"approve:{interp.station_id}"
    assert callback_data_by_action["reject"] == f"reject:{interp.station_id}"

    # simulate a reviewer tapping Approve
    action, station_id = parse_callback_data(callback_data_by_action["approve"])
    print(f"\n=== parsed tap: action={action} station={station_id} ===")
    assert station_id == interp.station_id
    decision = build_reviewer_decision(
        callback_data_by_action["approve"], reviewer_id="geo-daniel", note="confirmed via site visit"
    )
    report = draft_siting_report(interp, risk, gate, decision)
    print(f"filed report: human_reviewed={report.human_reviewed}, reviewer={report.reviewer_id}")
    assert type(report).__name__ == "Report"
    assert report.human_reviewed is True

    # simulate a reviewer tapping Reject instead
    decision2 = build_reviewer_decision(
        callback_data_by_action["reject"], reviewer_id="geo-daniel", note="needs a second sounding nearby"
    )
    resurvey = draft_siting_report(interp, risk, gate, decision2)
    print(f"reject outcome: {type(resurvey).__name__}, reason={resurvey.reason}")
    assert type(resurvey).__name__ == "ReSurveyFlag"

    # malformed callback_data must be rejected, not silently accepted
    try:
        parse_callback_data("not-a-real-callback")
        print("!! ERROR: should have rejected malformed callback_data")
    except ValueError as e:
        print(f"\nmalformed callback_data correctly rejected: {e}")

    print("\nAll Task 6 checks passed.")


if __name__ == "__main__":
    main()
