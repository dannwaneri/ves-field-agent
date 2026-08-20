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

- **Choba, University of Port Harcourt** — curve type (A) and layer
  count/lithology (5: topsoil, coarse sand, clay, gravel, conglomerate)
  are real published findings, from a search-result summary of
  [Interpretation of Resistivity Data in Identifying Potential Aquifer
  Horizons at Choba Field, University of Port-Harcourt, Rivers State,
  Nigeria](https://www.journalijar.com/article/54863/interpretation-of-resistivity-data-in-identifying-potential-aquifer-horizons-at-choba-field-university-of-port-harcourt-rivers-state-nigeria/).
  Full paper not fetched; AB/2-vs-resistivity numeric table not seen.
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

Bori and Etche are fully transcribed real data now. Choba is still
only a search-result summary (curve type + layer count, no numeric
table). Ogbogoro remains unreached - one direct fetch attempt failed
on DNS; its PDF hasn't been located via an alternate route yet.
Getting Choba's actual table and Ogbogoro's paper (from the source
PDFs directly, or from you if you have them) is a prerequisite for
fully closing Task 10 against all four originally-named sites - two
out of four are genuinely done, not all four.
