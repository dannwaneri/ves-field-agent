# Architecture

```mermaid
flowchart TD
    U[Field worker / NGO / driller:<br/>submits VES CSV reading] --> EP
    R[Geologist: taps Approve/Reject<br/>in Telegram] --> EP

    subgraph Runtime["AgentCore Runtime (app.py)"]
        direction TB
        EP[entrypoint: routes by payload shape]
        EP -->|csv_text| PIPE
        EP -->|reviewer_callback_data| CB

        subgraph PIPE["Deterministic pipeline - no LLM in this path (Requirement 6)"]
            direction TB
            P1[parse_ves_readings] --> P2[interpret_geoelectric_layers<br/>pyGIMLi inversion + H/A/K/Q]
            P2 --> P3[flag_risk<br/>leachate/saline/hydrocarbon/depth]
            P3 --> P4[evaluate_gate<br/>confidence + risk -> auto_file/escalate]
            P4 -->|auto_file| P5[draft_siting_report]
            P4 -->|escalate| P6[save_pending + send Telegram]
        end

        CB[process_reviewer_callback] --> P7[load_pending -> draft_siting_report<br/>with ReviewerDecision]
    end

    P2 & P3 & P4 & P5 & P6 & CB -.->|OTEL spans:<br/>station_id, curve_type, confidence,<br/>risk_flags, gate_decision, reviewer_approved| OTEL[(OTEL spans<br/>-> CloudWatch via ADOT)]

    P3 <-.->|region_history| MEM[(Region history store<br/>local JSON now,<br/>AgentCore Memory in production)]
    P6 <-.-> PEND[(Pending case store<br/>same pattern)]
    P6 --> TG[Telegram Bot API<br/>escalation message + Approve/Reject]

    P5 & P7 --> OUT[Output: filed report<br/>classification, confidence, layer detail,<br/>human_reviewed flag]
    OUT --> U

    subgraph AWS["AWS services"]
        Bedrock[Amazon Bedrock - model,<br/>for the optional LLM-assisted<br/>free-form input parsing path]
        AgentCoreRuntime[AgentCore Runtime - hosts app.py]
        AgentCoreMemory[AgentCore Memory - region history, production]
        CloudWatch[CloudWatch - OTEL trace export via ADOT]
    end

    Runtime -.->|deploy path| AWS
```

## Why the gate isn't an agent tool

`evaluate_gate` and `draft_siting_report` are never exposed to a
Strands agent as callable tools. Requirement 6 says that logic must be
"enforced in code, not left to the model's judgment alone" - so it
runs as plain orchestration code in the Runtime entrypoint instead.
The parse/interpret/flag_risk pipeline needs no LLM call at all and is
fully testable locally; a Strands agent's genuine value-add on top of
this (not yet built) would be free-form field-note parsing and
human-readable narration, both optional.

## Components

| Layer | Now | Production path |
|---|---|---|
| Interface | CSV payload to the Runtime entrypoint | Same, or a thin form/email-forward wrapper |
| Orchestration | `app.py` - deterministic pipeline + reviewer-callback handler | Same, deployed via `agentcore launch` |
| Interpretation | pyGIMLi (real inversion), H/A/K/Q classification | Same |
| Risk logic | Fixed + region-relative thresholds (see flag_risk.py calibration notes) | Same, thresholds refined with more regional data |
| Region history | Local JSON (`agent/memory_store.py`) | Amazon Bedrock AgentCore Memory, same interface |
| Pending cases | Local JSON (`agent/pending_store.py`) | Same swap |
| Reviewer interface | Telegram Bot API (message construction real; live send untested, no bot token available) | Same |
| Observability | OTEL spans with decision-path attributes, verified locally via in-memory exporter | CloudWatch via ADOT (`aws-opentelemetry-distro`), auto-wired by AgentCore Runtime |
