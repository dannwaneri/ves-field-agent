"""Task 7 validation: save/retrieve region history, regional
corroboration, and the no-history-yet path proceeding without error.
"""
from pathlib import Path

from ves_agent.agent.memory_store import STORE_PATH, get_region_history, save_interpretation
from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import interpret_geoelectric_layers
from ves_agent.tools.parse_readings import parse_ves_csv

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"


def load(name):
    return parse_ves_csv((DATA_DIR / name).read_text(encoding="utf-8")).readings[0]


def main():
    # start clean so this script is repeatable
    if STORE_PATH.exists():
        STORE_PATH.unlink()

    # 1. a region with no history yet must proceed without error
    interp1 = interpret_geoelectric_layers(load("onitsha_dumpsite_synthetic.csv"))
    history_before = get_region_history(interp1.region, exclude_station_id=interp1.station_id)
    print(f"1) history for '{interp1.region}' before any saves: {len(history_before)} records")
    assert history_before == []
    risk1 = flag_risk(interp1, region_history=history_before)
    assert risk1.region_history_checked == 0
    assert not any(f.signature == "regional_corroboration" for f in risk1.flags)
    print("   flag_risk with empty history: no crash, no corroboration flag (correct)")

    save_interpretation(interp1)
    print(f"   saved {interp1.station_id} to region history")

    # 2. a second reading in the SAME region should retrieve the first
    interp2 = interpret_geoelectric_layers(load("onitsha_dumpsite_synthetic_2.csv"))
    history_for_2 = get_region_history(interp2.region, exclude_station_id=interp2.station_id)
    print(f"\n2) history for '{interp2.region}' before station 2's own save: {len(history_for_2)} record(s)")
    assert len(history_for_2) == 1
    assert history_for_2[0].station_id == interp1.station_id

    risk2 = flag_risk(interp2, region_history=history_for_2)
    print(f"   region_history_checked={risk2.region_history_checked}")
    corroboration = next((f for f in risk2.flags if f.signature == "regional_corroboration"), None)
    print(f"   corroboration flag: {corroboration}")
    assert corroboration is not None
    assert risk2.region_history_checked == 1

    save_interpretation(interp2)

    # 3. a DIFFERENT region must not see this region's history (no cross-contamination)
    interp3 = interpret_geoelectric_layers(load("choba_synthetic.csv"))
    history_for_3 = get_region_history(interp3.region)
    print(f"\n3) history for unrelated region '{interp3.region}': {len(history_for_3)} record(s) (must be 0)")
    assert history_for_3 == []

    print("\nAll Task 7 checks passed.")


if __name__ == "__main__":
    main()
