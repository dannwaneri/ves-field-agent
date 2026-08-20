# VES Field Interpretation Agent

Turns raw VES (Vertical Electrical Sounding) field readings into a
siting or contamination report, and only asks a geologist for a
decision when the reading is ambiguous or risky.

Built with the [Strands Agents SDK](https://strandsagents.com/) for
the **Agents for Humans Hackathon** (Good Neighbor / Professional
track — serves drillers, NGO field workers, and communities near
contamination sites).

## Status

Early build. Implemented and validated so far:

- **Task 1 — parser** (`tools/parse_readings.py`): CSV -> normalized
  readings, malformed rows rejected individually without failing the
  batch.
- **Task 2 — interpretation** (`tools/interpret_layers.py`): real
  geoelectric inversion via [pyGIMLi](https://www.pygimli.org/) (not
  an LLM guess), H/A/K/Q curve classification, and **ambiguity-aware
  confidence** — when the data doesn't statistically support a stable
  layer count (a real, documented VES phenomenon called the
  equivalence/suppression problem), that ambiguity itself lowers
  confidence rather than being hidden behind a single chosen answer.
- **Task 3 — risk flagging** (`tools/flag_risk.py`): checks
  interpreted layers against leachate, saline intrusion, hydrocarbon,
  and insufficient-aquifer-depth signatures. An unclassifiable curve
  or ambiguous layer count is itself flagged, not silently passed
  through as "clean."

Not yet built: the confidence-gated escalation logic (Task 4), report
drafting (Task 5), Telegram reviewer interface (Task 6), AgentCore
Memory-backed region history (Task 7), AgentCore Runtime deployment
(Task 8), Observability wiring (Task 9), and validation against real
transcribed datasets for all four named sites (Task 10 — see
[docs/data_provenance.md](docs/data_provenance.md) for exactly what's
real vs. synthetic right now).

## Why this needs real computation, not an LLM guessing numbers

Curve classification and layer inversion are numeric geophysics, not
language reasoning. `interpret_geoelectric_layers` runs pyGIMLi's
actual forward model and inversion — a verifiable number, not a
model's guess. Validated empirically during this build: automatic
layer-count selection hit a real, literature-documented limitation
(the equivalence problem — different layer models can fit a curve
almost equally well when contrasts are gradual). Rather than pretend
that's solvable with a smarter threshold, the interpreter detects when
its own layer-count selection is a genuine plateau vs. still-improving
guesswork, and folds that into the confidence score. See
`interpret_layers.py`'s module docstring for the full reasoning.

## Setup

```bash
python -m venv .venv
.venv/Scripts/activate   # or source .venv/bin/activate on macOS/Linux
pip install strands-agents strands-agents-tools pygimli numpy
```

## Run the current pipeline

```bash
PYTHONPATH=src python scripts/generate_fixtures.py   # regenerate sample CSVs
PYTHONPATH=src python scripts/validate_pipeline.py    # parse -> interpret -> flag_risk
```

## License

MIT — see [LICENSE](LICENSE).
