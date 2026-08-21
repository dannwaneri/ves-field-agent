# Data provenance

This file exists so it's never ambiguous which numbers in this repo are
real published data and which are synthetic stand-ins - the spec this
project follows treats that distinction as load-bearing (Task 10 exists
specifically to validate against real data honestly).

**Correction (logged, not silently fixed):** an earlier version of this
file stated Bori and Etche surveys were "confirmed to exist as
published work." That was not true when written - they had not
actually been searched for, only asserted. Corrected below after
actually checking. Also tightening "paywalled" language throughout:
in every case so far, what actually happened is either (a) a numeric
table wasn't reachable from a search-result summary, which is not the
same claim as "paywalled," or (b) one direct fetch attempt failed with
a DNS/connection error (Ogbogoro), which is "unreachable," not
confirmed "paywalled" either. None of these sources have been
confirmed paywalled - full-text access just hasn't been attempted or
has failed for infrastructure reasons.

## Real, published, and cited (existence + high-level findings verified; numeric tables not yet extracted)

- **Choba, University of Port Harcourt** — **fully transcribed, real
  data**, promoted out of this section. See
  `data/real/choba_ves_stations.json`: one station (Lawn Tennis Field,
  UniPort), the paper's own IP12WIN-inverted layer table - same site
  and lithology sequence (topsoil, coarse sand, clay, gravel,
  conglomerate) `choba_synthetic.csv` was calibrated to describe, now
  with the real numbers instead of an invented table. [Evaluation of
  Resistivity Data for Delineating Potential Potable Water
  Accumulation Zone at Choba, Rivers State Nigeria](https://doi.org/10.51244/IJRSI.2025.120700155)
  (IJRSI, 2025). Cumulative-depth arithmetic checked and reconciles
  cleanly - no inconsistency found here, unlike Bori/Etche.

  Independently confirms the same "loose A-type labeling" pattern
  found twice in Etche: the paper's own text states the trend as
  ℓ1<ℓ2**>**ℓ3<ℓ4<ℓ5 - a real, non-monotonic dip at layer 3 - yet still
  calls it an "A-type curve" throughout. Third confirmed instance of
  this research community's loose convention. Our classifier correctly
  returns "unclassified" for this real sequence (5 layers,
  non-monotonic, beyond the reliable single-inflection zone) rather
  than repeating the paper's own loose label.
  [Original search-summary-only Choba paper](https://www.journalijar.com/article/54863/interpretation-of-resistivity-data-in-identifying-potential-aquifer-horizons-at-choba-field-university-of-port-harcourt-rivers-state-nigeria/)
  is a separate, still-unfetched source - this new one supersedes it
  for validation purposes since it has real numbers.
- **Onitsha dumpsite leachate plume** — the resistivity range used for
  the contamination risk threshold (3.12-8.7 ohm-m in contaminated
  zones, 14.6-44.3 ohm-m in less-affected profiles) is a real reported
  finding, from a search-result summary of [2D inversion of electrical
  resistivity investigation of contaminant plume around a dumpsite near
  Onitsha expressway, southeastern Nigeria](https://www.nature.com/articles/s41598-021-91019-3)
  (Scientific Reports, 2021 - open access via PMC, **not paywalled**).
  Full paper not fetched; range is from the search summary, not
  independently read from source.
- **Ogbogoro** — real paper confirmed to exist: [Resistivity Survey For
  Aquifer Delineation Using VES, Ogbogoro LGA, Port Harcourt](https://www.ijesr.org/index.php/ijesr/article/view/592).
  One direct fetch attempted and failed with a DNS/connection error
  (site unreachable from here) - not a confirmed paywall, just
  unreached. No findings extracted yet.
- **Bori** — **fully transcribed, real data**, promoted out of this
  section. See `data/real/bori_ves_stations.json`: 13 stations, each
  with the paper's own IPI2Win-inverted layer table (resistivity,
  thickness, depth per layer, RMS misfit) plus coordinates. This is
  the paper's *already-inverted* output, not raw field curves - usable
  to validate curve classification and risk-flagging directly, not our
  own inversion step. [Assessment of Aquifer Resistivity, Depth, and
  Thickness using VES in Parts of Bori Metropolis](https://doi.org/10.30574/wjarr.2024.24.2.3293)
  (CC BY 4.0, World Journal of Advanced Research and Reviews, 2024).
  One caveat found and documented in the JSON itself: the source paper
  has two internally inconsistent tables for 2 of its 13 stations
  (Kenpoly sec school field / BMGS bori field have swapped values
  between its p.3 and p.7 tables) - resolved using the Figure 2 panel
  captions as authoritative, flagged in the data file, not hidden.
- **Etche** — **fully transcribed, real data**, promoted out of this
  section. See `data/real/etche_ves_stations.json`: 8 stations, each
  with the paper's own ID Interpex-inverted layer table plus its own
  assigned curve type (A or KH). [Groundwater exploration using
  vertical electrical sounding techniques in parts of Etche Local
  Government Area of Rivers State, Nigeria](https://doi.org/10.30574/gjeta.2022.11.1.0070)
  (CC BY 4.0, Global Journal of Engineering and Technology Advances,
  2022). Checked cumulative-depth arithmetic for every station -
  several rows don't reconcile against their own printed thicknesses
  (documented per-station in the JSON, not corrected - guessing the
  "right" number would be fabrication).

  **This dataset also caught a real modeling bug and then reshaped how
  curve classification works.** Testing our classifier against these
  8 stations' own independently-assigned curve types (real ground
  truth, not something we invented) got only 1/8 matches at first. The
  investigation found two separate problems, not one: (1) our
  mechanical "chain every 3-layer window" rule doesn't match how these
  papers actually assign curve-type labels for >4-layer curves, and
  (2) at least one source paper contradicts its own data - Odufor's
  prose explicitly admits "the third layer has a resistivity value
  greater than the fourth layer" (a real decrease) while its own
  summary table still calls the curve "A" (monotonic). Real
  practitioners here classify by holistic shape-matching, not
  rigorous mechanical rules, and aren't perfectly consistent about it
  either. `interpret_layers.py`'s classifier was narrowed to only
  claim precision where it's actually earned: monotonic curves (any
  layer count) and single-inflection curves (<=4 layers, matching
  standard nomenclature) get a real label; anything with more than
  one inflection beyond 4 layers now returns "unclassified" rather
  than an invented multi-letter type - 3/8 exact matches after the
  fix, and the 5 remaining mismatches are the ones where the source
  paper's own label doesn't cleanly follow from its own numbers
  either. This also changed Bori's results: auto-file rate dropped
  from 13/13 to 3/13, because most of those stations' >4-layer curves
  were being confidently mislabeled before, not genuinely well
  classified.

## Synthetic, calibrated to real characterizations

- `data/samples/choba_synthetic.csv` — generated via pyGIMLi forward
  modelling from a 5-layer, strictly-increasing-resistivity model
  chosen to match Choba's published A-type/5-layer classification.
  The specific thickness and resistivity values per layer are
  plausible synthetic numbers, not transcribed from the source paper.
- `data/samples/onitsha_dumpsite_synthetic.csv` — the shallow layer's
  resistivity is anchored to the real published range above; deeper
  layers and exact geometry are synthetic.
- `data/samples/clean_aquifer_synthetic.csv` — a generic negative
  control, not tied to any specific published site.

## Not yet available

Bori, Etche, and Choba are all fully transcribed real data now.
Ogbogoro remains unreached - direct fetch attempts on ijesr.org fail
on DNS from this environment, and the domain didn't work from the
user's own browser either, suggesting it may simply be down rather
than blocked from this environment specifically. The user checked
their Downloads folder for a saved copy and found two other real
papers (an Etche duplicate, and the Choba paper now in this repo) but
not Ogbogoro.

**Three substitute candidates were found and deliberately rejected**,
rather than silently swapped in under Ogbogoro's name:
- A 10-station Ekiti State groundwater VES survey (WJARR-2022-0817) -
  real, well-formatted, CC BY 4.0, but basement-complex terrain, not
  the Niger Delta sedimentary geology (Benin Formation) the other
  three sites share. Would have broken regional consistency in the
  risk thresholds.
- A 12-station Obubra, Cross River State dumpsite/leachate VES survey
  (WJARR-2022-1222) - real, contamination-relevant, and notably
  contains genuine multi-letter curve-type ground truth (HKH, HAK,
  QHK, QHA) that could further stress-test the classifier. Rejected
  anyway: it's a different sedimentary basin (Asu River Group) from a
  neighboring but distinct state, not a Niger Delta / Rivers State
  site. Flagged here as a real option for a future, explicitly-labeled
  bonus/out-of-region validation pass - not folded in now.
- A Lokoja, Kogi State building-foundation resistivity-imaging study
  (GJETA-2024-0120) - wrong domain entirely (2D imaging for structural
  foundations, not VES groundwater siting) and wrong geology (basement
  complex). Not usable for this project regardless of region.

Getting the actual Ogbogoro paper (from the source, or from the user
directly) remains the one way to close Task 10 against all four
originally-named sites. Decision, made explicitly rather than by
default: three out of four real Niger Delta sites, cleanly documented,
is the final state for this pass - not diluted with an out-of-region
substitute just to reach four.
