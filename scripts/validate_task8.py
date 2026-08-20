"""Task 8 validation: the deterministic entrypoint core, exercised with
a multi-station batch to confirm per-station results don't interfere
with each other (the Python-level analog of Runtime session isolation
- actual concurrent-request isolation is an AgentCore Runtime property
once deployed, not something this module reimplements).
"""
from pathlib import Path

from app import process_reading_csv
from ves_agent.agent.memory_store import STORE_PATH

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"


def main():
    if STORE_PATH.exists():
        STORE_PATH.unlink()

    # combine three different stations' CSVs into one batch payload -
    # header once, then each station's rows
    parts = []
    for name in ["clean_aquifer_synthetic.csv", "onitsha_dumpsite_synthetic.csv", "onitsha_dumpsite_synthetic_2.csv"]:
        text = (DATA_DIR / name).read_text(encoding="utf-8")
        lines = text.splitlines()
        if not parts:
            parts.append(lines[0])  # header, once
        parts.extend(lines[1:])
    batch_csv = "\n".join(parts)

    result = process_reading_csv(batch_csv)
    print(f"stations_processed={result['stations_processed']}, rejected={len(result['rows_rejected'])}")
    for r in result["results"]:
        print(f"  {r['station_id']}: gate={r['gate_decision']} confidence={r['confidence']} reason={r['gate_reason']}")

    by_id = {r["station_id"]: r for r in result["results"]}
    assert result["stations_processed"] == 3
    assert by_id["CTL-1"]["gate_decision"] == "auto_file", "clean control case should auto-file"
    assert by_id["ONI-DUMP-1"]["gate_decision"] == "escalate"
    assert by_id["ONI-DUMP-2"]["gate_decision"] == "escalate"
    # process_reading_csv saves each station immediately after
    # processing it, inside the loop - so within a single batch call,
    # a later station in the same batch DOES see an earlier station's
    # save. Confirmed by running this (not assumed beforehand - an
    # earlier draft of this comment guessed the opposite and was
    # wrong): ONI-DUMP-2 correctly picks up regional_corroboration
    # from ONI-DUMP-1 processed earlier in the same call.
    assert "regional_corroboration" in by_id["ONI-DUMP-2"]["gate_reason"]
    print("\nAll Task 8 checks passed - stations are independently gated, and later")
    print("stations in the same batch correctly see earlier ones' saved history.")


if __name__ == "__main__":
    main()
