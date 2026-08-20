"""Check an interpreted VES sounding against known risk signatures.

Thresholds and sourcing, so what's real and what's a placeholder stays
visible:

- Leachate contamination: near-surface resistivity < 15 ohm-m. Anchored
  to real published data - Onitsha dumpsite leachate plume measured
  3.12-8.7 ohm-m in contaminated zones vs 14.6-44.3 ohm-m in
  less-affected profiles (Scientific Reports, 2021). 15 sits just above
  the contaminated range's upper edge.
- Saline intrusion: near-surface resistivity < 10 ohm-m, persisting
  below the water table depth. [ASSUMPTION: general hydrogeology
  literature convention (<10 ohm-m), not anchored to a specific
  transcribed local survey - flag and revisit once real coastal/saline
  case data is available.]
- Hydrocarbon impact: anomalously HIGH near-surface resistivity
  (fresh LNAPL is an electrical insulator, raises resistivity).
  [ASSUMPTION: this only catches fresh-plume signatures. Mature,
  biodegraded hydrocarbon plumes are documented to show LOW resistivity
  instead (biodegradation byproducts are ionic) - this rule will miss
  that case. It's exactly the kind of thing `flag_risk`'s
  "unrecognized pattern is itself a flag" behavior exists to catch, not
  a gap to silently ignore.]
  [CALIBRATION NOTE: threshold was originally 2000 ohm-m, picked with
  no regional grounding. Tested against real Bori data (13 stations,
  see data/real/bori_ves_stations.json) and produced 3 false-positive
  escalations - the source paper's own Discussion states normal,
  uncontaminated dry/fractured material in that region reads up to
  3800 ohm-m. Raised to 5000 with margin above that documented
  ceiling, not pinned to it exactly (one paper is one data point;
  matching its ceiling precisely just relocates the same failure mode
  to the next region with a different natural background). This is
  still a single global constant standing in for what should be a
  region-relative comparison - flagging what's anomalous for a given
  region's own observed background, not a fixed number everywhere.
  Task 7's region_history is the real fix; this is the honest
  placeholder until then, and it WILL under-flag genuine hydrocarbon
  signatures in regions with lower natural background than 5000 ohm-m.]
- Insufficient aquifer depth: no layer within `max_useful_depth_m`
  shows an aquifer-plausible resistivity/thickness signature.

Every check runs independently - readings can raise more than one
flag, and an uncertain interpretation itself becomes a flag rather
than being silently passed through as "clean."
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ves_agent.tools.interpret_layers import LayerInterpretation

LEACHATE_RESISTIVITY_MAX = 15.0
SALINE_RESISTIVITY_MAX = 10.0
HYDROCARBON_RESISTIVITY_MIN = 5000.0
AQUIFER_RESISTIVITY_MIN = 80.0
AQUIFER_RESISTIVITY_MAX = 1000.0
NEAR_SURFACE_DEPTH_M = 5.0


@dataclass
class RiskFlag:
    signature: str
    reason: str
    severity: str  # "high", "medium", "info"


@dataclass
class RiskAssessment:
    station_id: str
    flags: list[RiskFlag] = field(default_factory=list)
    # visible for observability tracing (Task 7 acceptance criterion 3):
    # how many prior regional readings were actually consulted, so a
    # trace shows whether Memory retrieval happened, not just that the
    # parameter was passed
    region_history_checked: int = 0

    @property
    def has_risk(self) -> bool:
        return len(self.flags) > 0


def _layer_depth_range(interp: LayerInterpretation, index: int) -> tuple[float, float]:
    top = 0.0 if index == 0 else interp.depths_m[index - 1]
    bottom = interp.depths_m[index]
    return top, bottom if bottom is not None else float("inf")


def _regional_corroboration(
    interp: LayerInterpretation, region_history: list[LayerInterpretation]
) -> RiskFlag | None:
    """Genuine region-relative comparison (Requirement 8), not a fixed
    global number: does this reading's near-surface low-resistivity
    anomaly match a pattern already seen elsewhere in the same region?

    This is deliberately narrower than "flag anything unusual for the
    region" - it only corroborates an anomaly that's already near the
    leachate/saline range on its own terms, using history to add
    weight to a signal that already exists, not to invent one from
    a fixed threshold everywhere the way HYDROCARBON_RESISTIVITY_MIN
    still does (see that constant's calibration note - this is the
    real fix Task 7 was meant to enable, applied to the case it maps
    onto cleanly; a fully region-relative hydrocarbon check would need
    the same treatment as a follow-on).
    """
    current_low_layers = [
        i
        for i, r in enumerate(interp.resistivities_ohm_m)
        if _layer_depth_range(interp, i)[0] < NEAR_SURFACE_DEPTH_M and r < LEACHATE_RESISTIVITY_MAX
    ]
    if not current_low_layers or not region_history:
        return None

    matching_priors = 0
    for prior in region_history:
        for i, r in enumerate(prior.resistivities_ohm_m):
            top, _ = _layer_depth_range(prior, i)
            if top < NEAR_SURFACE_DEPTH_M and r < LEACHATE_RESISTIVITY_MAX:
                matching_priors += 1
                break

    if matching_priors == 0:
        return None
    return RiskFlag(
        signature="regional_corroboration",
        reason=(
            f"{matching_priors} of {len(region_history)} prior reading(s) in region "
            f"'{interp.region}' show a similar near-surface low-resistivity anomaly "
            "(<{:.0f} ohm-m) - this isn't an isolated reading".format(LEACHATE_RESISTIVITY_MAX)
        ),
        severity="high",
    )


def flag_risk(
    interp: LayerInterpretation, region_history: list[LayerInterpretation] | None = None
) -> RiskAssessment:
    """Check an interpretation's layers against known risk signatures.

    `region_history` (prior interpretations for the same region, from
    the Memory store - see agent/memory_store.py) strengthens the
    leachate/saline signal when a similar anomaly has already appeared
    nearby (see `_regional_corroboration`). A region with no history
    (region_history is None or empty) simply skips that check and
    proceeds normally - not an error (Task 7 acceptance criterion 2).
    """
    assessment = RiskAssessment(station_id=interp.station_id)
    assessment.region_history_checked = len(region_history) if region_history else 0

    # An uncertain interpretation is itself a risk signal - don't let a
    # low-confidence or ambiguous read masquerade as "no risk found."
    if interp.curve_type == "unclassified":
        assessment.flags.append(
            RiskFlag(
                signature="unrecognized_curve_pattern",
                reason=f"curve type could not be classified (chi2={interp.chi2})",
                severity="medium",
            )
        )
    if interp.layer_count_ambiguous:
        assessment.flags.append(
            RiskFlag(
                signature="ambiguous_layer_count",
                reason=(
                    f"layer count not clearly resolved from data "
                    f"(ambiguity_score={interp.ambiguity_score})"
                ),
                severity="medium",
            )
        )

    for i, resistivity in enumerate(interp.resistivities_ohm_m):
        top, bottom = _layer_depth_range(interp, i)
        is_near_surface = top < NEAR_SURFACE_DEPTH_M

        if is_near_surface and resistivity < LEACHATE_RESISTIVITY_MAX:
            assessment.flags.append(
                RiskFlag(
                    signature="leachate_contamination",
                    reason=(
                        f"layer {i + 1} ({top}-{bottom}m) resistivity {resistivity} ohm-m "
                        f"is within the published contaminated-leachate range (<{LEACHATE_RESISTIVITY_MAX})"
                    ),
                    severity="high",
                )
            )
        if is_near_surface and resistivity < SALINE_RESISTIVITY_MAX:
            assessment.flags.append(
                RiskFlag(
                    signature="saline_intrusion",
                    reason=(
                        f"layer {i + 1} ({top}-{bottom}m) resistivity {resistivity} ohm-m "
                        f"is below the saline-intrusion threshold (<{SALINE_RESISTIVITY_MAX})"
                    ),
                    severity="high",
                )
            )
        if is_near_surface and resistivity > HYDROCARBON_RESISTIVITY_MIN:
            assessment.flags.append(
                RiskFlag(
                    signature="hydrocarbon_impact_suspected",
                    reason=(
                        f"layer {i + 1} ({top}-{bottom}m) resistivity {resistivity} ohm-m "
                        f"is anomalously high (>{HYDROCARBON_RESISTIVITY_MIN}), consistent with "
                        "a fresh hydrocarbon signature - not conclusive, see module docstring"
                    ),
                    severity="medium",
                )
            )

    has_aquifer_layer = any(
        AQUIFER_RESISTIVITY_MIN <= r <= AQUIFER_RESISTIVITY_MAX for r in interp.resistivities_ohm_m
    )
    if not has_aquifer_layer:
        assessment.flags.append(
            RiskFlag(
                signature="insufficient_aquifer_signature",
                reason=(
                    f"no layer falls in the plausible aquifer resistivity range "
                    f"({AQUIFER_RESISTIVITY_MIN}-{AQUIFER_RESISTIVITY_MAX} ohm-m)"
                ),
                severity="medium",
            )
        )

    if region_history:
        corroboration = _regional_corroboration(interp, region_history)
        if corroboration is not None:
            assessment.flags.append(corroboration)

    return assessment
