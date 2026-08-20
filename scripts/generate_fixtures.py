"""Generate synthetic VES fixture CSVs, calibrated to real published
site characterizations - NOT transcribed field data.

Choba: calibrated to the published curve type (A) and layer count (5:
topsoil, coarse sand, clay, gravel, conglomerate) from "Interpretation
of Resistivity Data in Identifying Potential Aquifer Horizons at Choba
Field, University of Port-Harcourt, Rivers State, Nigeria." Exact
resistivity/thickness numbers are plausible synthetic values, not the
paper's raw table (which wasn't accessible to transcribe).

Onitsha dumpsite: the shallow contaminated-zone resistivity range
(3.12-8.7 ohm-m) is taken directly from the published range in
"2D inversion of electrical resistivity investigation of contaminant
plume around a dumpsite near Onitsha expressway" (Scientific Reports,
2021) - that specific number is real, the surrounding layers are
synthetic to complete a plausible sounding.

Swap these for real transcribed tables once the source PDFs are
available - see docs/data_provenance.md.
"""
from pathlib import Path

import numpy as np
from pygimli.physics import VESManager

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"
STANDARD_AB2 = [1, 1.5, 2, 3, 4, 6, 8, 10, 15, 20, 30, 40, 60, 80, 100, 130, 160, 200]


def write_ves_csv(
    path: Path, station_id: str, region: str, thk: list[float], res: list[float], seed: int = 0
):
    ab2 = np.array(STANDARD_AB2, dtype=float)
    mn2 = ab2 / 3.0
    mgr = VESManager()
    rhoa_clean = np.array(mgr.simulate(thk + res, ab2=ab2, mn2=mn2))

    # Real field readings always carry measurement noise; a noiseless
    # curve makes chi2-based model selection meaningless (any layer
    # count "fits perfectly"). 3% relative noise approximates typical
    # field instrument repeatability.
    rng = np.random.default_rng(seed)
    rhoa = rhoa_clean * (1 + rng.normal(0, 0.03, size=rhoa_clean.shape))

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("station_id,region,ab2_m,mn2_m,apparent_resistivity_ohm_m\n")
        for a, m, r in zip(ab2, mn2, rhoa):
            f.write(f"{station_id},{region},{a},{m},{round(float(r), 2)}\n")
    print(f"wrote {path} ({len(ab2)} points, true thk={thk} res={res})")


def main():
    # Choba: A-type, 5 layers, resistivity strictly increasing with depth
    # (topsoil < coarse sand < clay < gravel < conglomerate), matching
    # the published classification.
    write_ves_csv(
        DATA_DIR / "choba_synthetic.csv",
        station_id="CHB-1",
        region="Choba",
        thk=[1.5, 4.0, 6.0, 12.0],
        res=[120.0, 300.0, 550.0, 950.0, 1500.0],
        seed=1,
    )

    # Onitsha dumpsite: shallow layer resistivity anchored to the real
    # published contaminated range (3.12-8.7 ohm-m), higher-resistivity
    # layers below to represent uncontaminated substrate.
    write_ves_csv(
        DATA_DIR / "onitsha_dumpsite_synthetic.csv",
        station_id="ONI-DUMP-1",
        region="Onitsha-dumpsite",
        thk=[1.0, 3.0],
        res=[6.0, 45.0, 300.0],  # 6.0 ohm-m sits in the real 3.12-8.7 published range
        seed=2,
    )

    # A second Onitsha-dumpsite station nearby, for Task 7's region
    # history / regional corroboration test - similar shallow
    # contamination signature to the first station.
    write_ves_csv(
        DATA_DIR / "onitsha_dumpsite_synthetic_2.csv",
        station_id="ONI-DUMP-2",
        region="Onitsha-dumpsite",
        thk=[1.2, 3.5],
        res=[7.5, 50.0, 280.0],  # 7.5 ohm-m also sits in the real 3.12-8.7 range
        seed=4,
    )

    # A clean control case for the same region archetype - no
    # contamination signature, for the risk-flag negative-control test.
    write_ves_csv(
        DATA_DIR / "clean_aquifer_synthetic.csv",
        station_id="CTL-1",
        region="control",
        thk=[2.0, 5.0],
        res=[150.0, 400.0, 1200.0],
        seed=3,
    )


if __name__ == "__main__":
    main()
