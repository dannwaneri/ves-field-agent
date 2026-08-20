"""Task 1 + Task 2 validation: parse each fixture CSV, run inversion +
classification, and print the result against what we know it should be.
"""
from pathlib import Path

from ves_agent.tools.flag_risk import flag_risk
from ves_agent.tools.interpret_layers import interpret_geoelectric_layers
from ves_agent.tools.parse_readings import parse_ves_csv

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"


def main():
    for csv_path in sorted(DATA_DIR.glob("*.csv")):
        print(f"\n=== {csv_path.name} ===")
        result = parse_ves_csv(csv_path.read_text(encoding="utf-8"))
        if result.rejected_rows:
            print("rejected:", result.rejected_rows)
        for reading in result.readings:
            interp = interpret_geoelectric_layers(reading)
            print(
                f"  station={interp.station_id} region={interp.region} "
                f"type={interp.curve_type} layers={interp.layer_count} "
                f"confidence={interp.confidence} chi2={interp.chi2}"
            )
            print(f"    thicknesses_m={interp.thicknesses_m}")
            print(f"    resistivities_ohm_m={interp.resistivities_ohm_m}")
            print(f"    {interp.fit_quality_note}")

            risk = flag_risk(interp)
            if risk.has_risk:
                for flag in risk.flags:
                    print(f"    [RISK:{flag.severity}] {flag.signature} - {flag.reason}")
            else:
                print("    [no risk flags]")


if __name__ == "__main__":
    main()
