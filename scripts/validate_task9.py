"""Task 9 validation: real OTEL spans, captured in-memory (no AWS
needed for this) and inspected for the full decision path - both the
auto-file case (criterion 1) and the escalate-then-review case
(criterion 2, including the reviewer's decision in a *separate* call).
"""
from pathlib import Path

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

# wire a real SDK provider with an in-memory exporter BEFORE importing
# app.py, so app.py's module-level `trace.get_tracer(...)` picks it up
exporter = InMemorySpanExporter()
provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(exporter))
trace.set_tracer_provider(provider)

import app  # noqa: E402
from ves_agent.agent.memory_store import STORE_PATH as MEMORY_STORE_PATH  # noqa: E402
from ves_agent.agent.pending_store import STORE_PATH as PENDING_STORE_PATH  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"


def span_attrs(span):
    return dict(span.attributes)


def main():
    for p in (MEMORY_STORE_PATH, PENDING_STORE_PATH):
        if p.exists():
            p.unlink()

    # 1. auto-file case
    clean_csv = (DATA_DIR / "clean_aquifer_synthetic.csv").read_text(encoding="utf-8")
    result1 = app.process_reading_csv(clean_csv)
    print("=== 1) auto-file case result ===")
    print(result1["results"][0])

    spans = exporter.get_finished_spans()
    station_span = next(s for s in spans if s.name == "station_decision")
    attrs = span_attrs(station_span)
    print("\ntrace attributes for the auto-file case:")
    for k, v in attrs.items():
        print(f"  {k} = {v}")
    for required in ["ves.station_id", "ves.curve_type", "ves.confidence", "ves.risk_flags", "ves.gate_decision", "ves.gate_reason"]:
        assert required in attrs, f"missing {required} in trace"
    assert attrs["ves.gate_decision"] == "auto_file"
    print("\n1) PASS: full reasoning path present in trace for the auto-file case")

    exporter.clear()

    # 2. escalate case, then a SEPARATE reviewer callback
    onitsha_csv = (DATA_DIR / "onitsha_dumpsite_synthetic.csv").read_text(encoding="utf-8")
    result2 = app.process_reading_csv(onitsha_csv)
    print("\n=== 2) escalate case result ===")
    print(result2["results"][0])
    station_id = result2["results"][0]["station_id"]
    assert result2["results"][0]["gate_decision"] == "escalate"
    assert result2["results"][0]["outcome_type"] == "PendingReview"

    escalation_spans = exporter.get_finished_spans()
    esc_attrs = span_attrs(next(s for s in escalation_spans if s.name == "station_decision"))
    assert esc_attrs["ves.gate_decision"] == "escalate"
    assert esc_attrs["ves.outcome_type"] == "PendingReview"
    print("   escalation trace present, gate_decision=escalate, outcome=PendingReview")

    exporter.clear()

    # reviewer taps Approve, in a SEPARATE call - this is the part that
    # needed pending_store.py to even be possible
    review_result = app.process_reviewer_callback(
        callback_data=f"approve:{station_id}", reviewer_id="geo-daniel", note="confirmed on site"
    )
    print("\n=== 3) reviewer callback result (separate invocation) ===")
    print(review_result)
    assert review_result["outcome_type"] == "Report"

    review_spans = exporter.get_finished_spans()
    review_span = next(s for s in review_spans if s.name == "reviewer_callback")
    review_attrs = span_attrs(review_span)
    print("\ntrace attributes for the reviewer decision:")
    for k, v in review_attrs.items():
        print(f"  {k} = {v}")
    for required in ["ves.station_id", "ves.reviewer_id", "ves.reviewer_approved", "ves.outcome_type"]:
        assert required in review_attrs, f"missing {required} in reviewer trace"
    assert review_attrs["ves.reviewer_approved"] is True
    assert review_attrs["ves.outcome_type"] == "Report"
    print("\n2) PASS: escalation trace + separate reviewer-decision trace both present and linkable by station_id")

    print("\nAll Task 9 checks passed.")


if __name__ == "__main__":
    main()
