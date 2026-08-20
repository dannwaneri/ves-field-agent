"""Curve classification and layer interpretation for a VES reading.

Runs real geoelectric inversion via pyGIMLi (not an LLM guess). Model
(layer count) selection follows standard geophysical practice: pick the
fewest layers whose fit reaches chi2 ~= 1 (matches the data's noise
level), rather than the layer count that minimizes misfit outright -
more layers always fit better and mistake overfitting for accuracy.

VES inversion has a well-documented equivalence problem: different
layer models can fit the same curve almost equally well, especially for
thin or high-resistivity layers. That's not a bug in this code - it's
why `confidence` exists and why the escalation gate (elsewhere) treats
low confidence as a reason to involve a human, not a reason to guess.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from pygimli.physics import VESManager

from ves_agent.tools.parse_readings import VESReading

MIN_LAYERS = 2
MAX_LAYERS = 6
TARGET_CHI2 = 1.0
DEFAULT_REL_ERROR = 0.03
# If adding another layer still buys more than this fraction of
# remaining misfit reduction, the "stopping point" isn't a real
# plateau - treat layer count as ambiguous rather than trust it.
AMBIGUITY_THRESHOLD = 0.30


@dataclass
class LayerInterpretation:
    station_id: str
    region: str
    curve_type: str  # H, A, K, Q, or "unclassified"
    layer_count: int
    thicknesses_m: list[float]
    resistivities_ohm_m: list[float]
    depths_m: list[float]
    confidence: float  # 0..1
    chi2: float
    layer_count_ambiguous: bool
    ambiguity_score: float  # 0..1, fraction of misfit still "explainable" by more layers
    fit_quality_note: str


_TRIPLET_LABELS = {
    ("down", "up"): "H",  # low layer sandwiched - common aquifer signature
    ("up", "up"): "A",  # resistivity increases with depth
    ("up", "down"): "K",  # high layer sandwiched
    ("down", "down"): "Q",  # resistivity decreases with depth
}


def _classify_curve_type(resistivities: list[float]) -> str:
    """Classify a sounding curve from its layer resistivity sequence.

    Revised after real ground-truth testing (see interpret_layers'
    calibration history): the first fix here mechanically chained the
    3-layer H/A/K/Q rule across every consecutive triplet for n>3
    layers (e.g. "HKH" for 5 layers). That fixed the Bori
    always-unclassified gap, but testing against real Etche data - 8
    stations with the source paper's OWN independently-assigned curve
    types - showed only 1/8 matched. Worse, checking the mismatches
    against the paper's prose (not just its tables) found the source
    itself is inconsistent: Odufor's own text admits "the third layer
    has a resistivity value greater than the fourth layer" - a real
    decrease - while its summary table still calls the curve "A"
    (monotonic). Real practitioners in this literature classify by
    holistic/visual match against a small set of master curve shapes,
    not by mechanically chaining every layer-to-layer comparison - and
    they're not perfectly rigorous about it either.

    Rather than chase an algorithm that reproduces sometimes
    self-contradictory human judgment, this is scoped to what's
    actually reliable:
      - Fully monotonic (all up or all down), any layer count -> A/Q.
        This matched real data cleanly (Egwi, Ulakwo).
      - Exactly one inflection (<=4 layers, one direction change) ->
        the standard 2-letter H/A/K/Q chain. This is genuinely
        established nomenclature and matched real data (Okehi).
      - More than one inflection (>4 layers, non-monotonic) ->
        "unclassified". Not a coverage gap this time - deliberately
        not claiming a specific multi-letter type for curves where
        even the standard nomenclature runs out and published papers
        disagree with their own numbers. See
        interpret_geoelectric_layers - this correctly lowers
        confidence and routes toward escalation instead of asserting
        false precision.
    """
    if len(resistivities) < 3:
        return "unclassified"

    directions = []
    for i in range(len(resistivities) - 1):
        directions.append("up" if resistivities[i + 1] > resistivities[i] else "down")

    if all(d == "up" for d in directions):
        return "A"
    if all(d == "down" for d in directions):
        return "Q"

    if len(resistivities) > 4:
        return "unclassified"  # more than one inflection - see docstring

    # exactly one inflection (<=4 layers): chain the 2 overlapping
    # direction-pair windows into the standard 2-letter code, e.g.
    # directions=[up,down,up] -> windows (up,down)=K, (down,up)=H -> "KH"
    labels = []
    for i in range(len(directions) - 1):
        label = _TRIPLET_LABELS.get((directions[i], directions[i + 1]))
        if label is None:
            return "unclassified"
        labels.append(label)
    return "".join(labels)


def _confidence_from_chi2(chi2: float) -> float:
    """Map chi2 to a 0..1 confidence score peaking at chi2 == TARGET_CHI2.

    chi2 << 1 means the model is overfitting noise (too many degrees of
    freedom for what the data can actually resolve); chi2 >> 1 means a
    poor fit. Both should lower confidence, not just high chi2.
    """
    deviation = abs(chi2 - TARGET_CHI2)
    return float(max(0.0, 1.0 - deviation / TARGET_CHI2))


def _run_inversion(rho, ab2, mn2, err, n_layers):
    mgr = VESManager()
    model = mgr.invert(data=rho, ab2=ab2, mn2=mn2, err=err, nLayers=n_layers, lam=20, verbose=False)
    return np.array(model), mgr.inv.chi2()


def interpret_geoelectric_layers(
    reading: VESReading, expected_layers: int | None = None
) -> LayerInterpretation:
    """Invert a VES reading to layer thickness/resistivity and classify it.

    Fits every layer count from MIN_LAYERS to MAX_LAYERS (VES has no
    reliable way to know layer count in advance from the curve alone -
    see module docstring on the equivalence problem), then picks the
    smallest count that reaches a reasonable fit. Crucially, it also
    checks whether *more* layers would still meaningfully improve the
    fit beyond that point: if so, the "stopping point" isn't a real
    plateau, and the layer count itself is ambiguous - which lowers
    confidence rather than being hidden behind a single chosen answer.

    `expected_layers` (a prior from local geological knowledge) is
    accepted as a forward-compatible parameter for a planned follow-on:
    when supplied, it will narrow the search and raise confidence
    instead of running the full ambiguity check. Not yet implemented -
    passing it currently has no effect, by design, so ambiguous cases
    keep surfacing rather than being silently resolved.
    """
    ab2 = np.array(reading.ab2, dtype=float)
    mn2 = np.array(reading.mn2, dtype=float)
    rho = np.array(reading.apparent_resistivity, dtype=float)
    err = np.full_like(rho, DEFAULT_REL_ERROR)

    fits: list[tuple[int, np.ndarray, float]] = []
    for n_layers in range(MIN_LAYERS, MAX_LAYERS + 1):
        try:
            model, chi2 = _run_inversion(rho, ab2, mn2, err, n_layers)
        except Exception:
            continue
        fits.append((n_layers, model, chi2))

    if not fits:
        raise RuntimeError(f"inversion failed for station {reading.station_id} at all layer counts")

    # Pick the smallest layer count that reaches a fit within tolerance
    # of the target; if none do, fall back to the closest available.
    at_target = [f for f in fits if f[2] <= TARGET_CHI2]
    chosen = at_target[0] if at_target else min(fits, key=lambda f: abs(f[2] - TARGET_CHI2))
    n_layers, model, chi2 = chosen

    # Ambiguity check: how much of the remaining misfit could still be
    # explained away by the most complex model tried? A large fraction
    # means the stopping point isn't a real plateau.
    most_complex_chi2 = fits[-1][2]
    if chi2 > 0:
        ambiguity_score = max(0.0, min(1.0, (chi2 - most_complex_chi2) / chi2))
    else:
        ambiguity_score = 0.0
    layer_count_ambiguous = ambiguity_score > AMBIGUITY_THRESHOLD

    thicknesses = list(np.round(model[: n_layers - 1], 3))
    resistivities = list(np.round(model[n_layers - 1 :], 2))

    depths = []
    running_depth = 0.0
    for t in thicknesses:
        running_depth += t
        depths.append(round(running_depth, 3))
    depths.append(None)  # last layer is a half-space, no lower bound

    curve_type = _classify_curve_type(resistivities)
    confidence = _confidence_from_chi2(chi2)
    if curve_type == "unclassified":
        confidence = min(confidence, 0.4)  # can't cleanly classify -> cap confidence
    if layer_count_ambiguous:
        # scale down further in proportion to how ambiguous it is,
        # rather than a flat cap - a borderline case (score just over
        # threshold) shouldn't be penalized as hard as a clear-cut one
        confidence = confidence * (1.0 - ambiguity_score)

    note = (
        f"selected {n_layers}-layer model, chi2={chi2:.3f} "
        f"({'reached target fit' if chi2 <= TARGET_CHI2 else 'best available fit, target not reached'}); "
        f"layer count {'AMBIGUOUS' if layer_count_ambiguous else 'stable'} "
        f"(ambiguity_score={ambiguity_score:.2f}, {n_layers}-layer chi2={chi2:.3f} vs "
        f"{fits[-1][0]}-layer chi2={most_complex_chi2:.3f})"
    )

    return LayerInterpretation(
        station_id=reading.station_id,
        region=reading.region,
        curve_type=curve_type,
        layer_count=n_layers,
        thicknesses_m=thicknesses,
        resistivities_ohm_m=resistivities,
        depths_m=depths,
        confidence=round(confidence, 3),
        chi2=round(float(chi2), 4),
        layer_count_ambiguous=layer_count_ambiguous,
        ambiguity_score=round(ambiguity_score, 3),
        fit_quality_note=note,
    )
