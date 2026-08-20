# Data provenance

This file exists so it's never ambiguous which numbers in this repo are
real published data and which are synthetic stand-ins - the spec this
project follows treats that distinction as load-bearing (Task 10 exists
specifically to validate against real data honestly).

## Real, published, and cited

- **Choba, University of Port Harcourt** — curve type (A) and layer
  count/lithology (5: topsoil, coarse sand, clay, gravel, conglomerate)
  are real published findings. [Interpretation of Resistivity Data in
  Identifying Potential Aquifer Horizons at Choba Field, University of
  Port-Harcourt, Rivers State, Nigeria](https://www.journalijar.com/article/54863/interpretation-of-resistivity-data-in-identifying-potential-aquifer-horizons-at-choba-field-university-of-port-harcourt-rivers-state-nigeria/).
  The exact AB/2-vs-resistivity numeric table was not accessible (paper
  behind a source we couldn't fetch) - only the classification result.
- **Onitsha dumpsite leachate plume** — the resistivity range used for
  the contamination risk threshold (3.12-8.7 ohm-m in contaminated
  zones, 14.6-44.3 ohm-m in less-affected profiles) is a real reported
  finding. [2D inversion of electrical resistivity investigation of
  contaminant plume around a dumpsite near Onitsha expressway,
  southeastern Nigeria](https://www.nature.com/articles/s41598-021-91019-3)
  (Scientific Reports, 2021).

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

Ogbogoro, Bori, and Etche VES surveys are referenced in the original
spec and confirmed to exist as published work, but their data tables
weren't reachable during this build. Real transcribed data for these
(or corrected/expanded Choba data) is a prerequisite for Task 10
(validation against transcribed datasets) - see that task before
claiming validation against all four sites named in the spec.
