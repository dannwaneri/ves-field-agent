"""Parse raw VES field CSV data into normalized readings.

Expected CSV columns: station_id, region, ab2_m, mn2_m, apparent_resistivity_ohm_m
One row per electrode-spacing measurement; multiple rows share a station_id.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from io import StringIO

REQUIRED_COLUMNS = {"station_id", "region", "ab2_m", "mn2_m", "apparent_resistivity_ohm_m"}


@dataclass
class VESReading:
    station_id: str
    region: str
    ab2: list[float] = field(default_factory=list)
    mn2: list[float] = field(default_factory=list)
    apparent_resistivity: list[float] = field(default_factory=list)


@dataclass
class ParseResult:
    readings: list[VESReading]
    rejected_rows: list[dict]


def _parse_row(row: dict, line_no: int) -> tuple[dict | None, str | None]:
    missing = REQUIRED_COLUMNS - row.keys()
    if missing:
        return None, f"line {line_no}: missing columns {sorted(missing)}"
    try:
        ab2 = float(row["ab2_m"])
        mn2 = float(row["mn2_m"])
        rho = float(row["apparent_resistivity_ohm_m"])
    except (TypeError, ValueError) as exc:
        return None, f"line {line_no}: non-numeric value ({exc})"
    if ab2 <= 0 or mn2 <= 0:
        return None, f"line {line_no}: electrode spacing must be positive (ab2={ab2}, mn2={mn2})"
    if mn2 >= ab2:
        return None, f"line {line_no}: MN/2 ({mn2}) must be less than AB/2 ({ab2})"
    if rho <= 0:
        return None, f"line {line_no}: apparent resistivity must be positive (got {rho})"
    return {
        "station_id": row["station_id"].strip(),
        "region": row["region"].strip(),
        "ab2": ab2,
        "mn2": mn2,
        "rho": rho,
    }, None


def parse_ves_csv(csv_text: str) -> ParseResult:
    """Parse VES field CSV text into per-station readings.

    Malformed rows are rejected individually with a specific reason;
    valid rows in the same file are still processed (Requirement/edge
    case: partial-file failures must not block the rest of the batch).
    """
    reader = csv.DictReader(StringIO(csv_text))
    stations: dict[str, VESReading] = {}
    rejected: list[dict] = []

    for line_no, row in enumerate(reader, start=2):  # header is line 1
        parsed, error = _parse_row(row, line_no)
        if error:
            rejected.append({"line": line_no, "raw": row, "reason": error})
            continue
        station_id = parsed["station_id"]
        if station_id not in stations:
            stations[station_id] = VESReading(station_id=station_id, region=parsed["region"])
        reading = stations[station_id]
        reading.ab2.append(parsed["ab2"])
        reading.mn2.append(parsed["mn2"])
        reading.apparent_resistivity.append(parsed["rho"])

    # a station needs at least 4 spacing points to be worth interpreting
    valid_readings = []
    for reading in stations.values():
        if len(reading.ab2) < 4:
            rejected.append(
                {
                    "line": None,
                    "raw": {"station_id": reading.station_id},
                    "reason": (
                        f"station {reading.station_id}: only {len(reading.ab2)} valid "
                        "spacing points (need >= 4 to attempt interpretation)"
                    ),
                }
            )
            continue
        valid_readings.append(reading)

    return ParseResult(readings=valid_readings, rejected_rows=rejected)
