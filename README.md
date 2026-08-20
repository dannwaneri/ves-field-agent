# VES Field Interpretation Agent

Turns raw VES (Vertical Electrical Sounding) field readings into a
siting or contamination report, and only asks a geologist for a
decision when the reading is ambiguous or risky.

Built with the [Strands Agents SDK](https://strandsagents.com/) for
the **Agents for Humans Hackathon** (Good Neighbor / Professional
track — serves drillers, NGO field workers, and communities near
contamination sites).

## Status

Tasks 1-9 implemented and validated. Not yet done: full validation
against real transcribed datasets for all four named sites (Task 10 -
Bori is fully real and validated end-to-end; Choba/Onitsha are real
published characterizations with synthetic curves calibrated to them;
Ogbogoro/Etche numeric tables still need to be pulled from source. See
[docs/data_provenance.md](docs/data_provenance.md) for the exact
breakdown).

Also not yet done, discovered while building Task 9: neither
`agentcore launch` (real AWS deployment) nor a live Telegram bot has
actually been exercised - both need credentials this environment
doesn't have. Everything up to that boundary is real, tested code;
past it is "correctly built, not yet proven against the live service."

- **Task 1 - parser** (`tools/parse_readings.py`): CSV -> normalized
  readings, malformed rows rejected individually without failing the
  batch.
- **Task 2 - interpretation** (`tools/interpret_layers.py`): real
  geoelectric inversion via [pyGIMLi](https://www.pygimli.org/) (not
  an LLM guess), H/A/K/Q curve classification (extended to n-layer
  curves, e.g. "HKH" for 5 layers), and **ambiguity-aware confidence**
  - when the data doesn't statistically support a stable layer count
  (the real, documented VES equivalence/suppression problem), that
  ambiguity itself lowers confidence rather than being hidden.
- **Task 3 - risk flagging** (`tools/flag_risk.py`): leachate, saline
  intrusion, hydrocarbon, and insufficient-aquifer-depth signatures.
  An unclassifiable curve or ambiguous layer count is itself flagged.
- **Task 4 - escalation gate** (`agent/escalation_gate.py`):
  deterministic auto-file/escalate decision, enforced with a
  token-based guard so a report can't be filed without a real gate
  decision - verified against a hand-built (forged) decision.
- **Task 5 - report drafting** (`tools/draft_report.py`): the only
  place a report gets produced, strictly through the gate or an
  explicit reviewer approval. Rejection produces a re-survey flag,
  never a report.
- **Task 6 - Telegram reviewer interface**
  (`agent/telegram_review.py`): escalation message + Approve/Reject
  keyboard, callback parsing feeds straight into Task 5's
  `ReviewerDecision`. The actual Telegram HTTP call is real,
  deployable code, untested against a live bot (no token available in
  this environment).
- **Task 7 - region history** (`agent/memory_store.py`): local
  JSON-backed now, same interface Amazon Bedrock AgentCore Memory
  would expose in production. Wired into `flag_risk` as genuine
  region-relative comparison ("this matches N prior readings nearby"),
  not another fixed global number.
- **Task 8 - AgentCore Runtime deployment** (`app.py`): wraps the
  pipeline in `BedrockAgentCoreApp`. Deliberate design choice: the
  escalation gate and report drafting are plain orchestration code in
  the entrypoint, not agent tools the model could call, skip, or be
  prompted around - Requirement 6 says that logic must be "enforced in
  code, not left to the model's judgment alone," so it isn't exposed
  to the model at all. Validated locally (multi-station batch,
  cross-station region-history isolation confirmed); actual `agentcore
  launch` deployment needs AWS Bedrock access this environment doesn't
  currently have working (same account/quota issue as the sibling
  perk-pilot project).
- **Task 9 - observability** (`app.py`, OTEL spans): every decision
  point (interpretation, risk flags, gate decision, reviewer action)
  is wrapped in a real OTEL span with structured attributes, verified
  locally with `opentelemetry`'s in-memory exporter - real spans with
  real content, just not yet exported to CloudWatch since that needs a
  live deployment. Closed a real gap found while building this: a
  reviewer's Approve/Reject tap arrives in a *separate* invocation
  from the original escalation, so `agent/pending_store.py` now
  persists the escalated case's interpretation/risk/gate between those
  two calls - without it there'd be nothing for the reviewer's
  decision to apply to.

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
pip install -e .
```

## Run the current pipeline

```bash
python scripts/generate_fixtures.py   # regenerate synthetic sample CSVs
python scripts/validate_pipeline.py   # parse -> interpret -> flag_risk (Tasks 1-3)
python scripts/validate_bori_real.py  # same, against the real Bori dataset
python scripts/validate_task5.py      # report drafting outcomes
python scripts/validate_task6.py      # Telegram message/callback loop
python scripts/validate_task7.py      # region history / corroboration
python scripts/validate_task8.py      # multi-station Runtime entrypoint core
python scripts/validate_task9.py      # OTEL trace content, incl. reviewer callback
```

## Deploying to AgentCore Runtime

```bash
pip install bedrock-agentcore-starter-toolkit
agentcore configure -e app.py
agentcore launch
```

Needs AWS credentials with Bedrock model access enabled - not yet
verified against a live deployment in this repo's history (see
Status above).

## License

MIT — see [LICENSE](LICENSE).
