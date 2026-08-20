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
- **Etche** — real paper confirmed to exist, with a real finding from
  a search-result summary of [Groundwater exploration using vertical
  electrical sounding techniques in parts of Etche Local Government
  Area of Rivers State, Nigeria](https://gjeta.com/content/groundwater-exploration-using-vertical-electrical-sounding-techniques-parts-etche-local):
  resistivity trend 228.7-5872 ohm-m, described as an overall increase,
  6 layers (silt, fine sand, medium sand, silty sand, fine sand, medium
  sand). Full paper not fetched; numeric table not seen.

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

None of the four sites (Choba, Ogbogoro, Bori, Etche) have their real
numeric AB/2-vs-resistivity tables in this repo yet - only
high-level, search-summarized findings for three of them (Choba,
Etche) and bare confirmation-of-existence for the fourth (Ogbogoro).
Getting actual transcribed tables (from the source PDFs directly, or
from you if you have them) is a prerequisite for Task 10 (validation
against transcribed datasets) - don't claim that task is satisfied by
anything in this repo as of this commit.
