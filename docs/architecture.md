# Architecture

```mermaid
flowchart TD
    U[Field worker / NGO / driller:<br/>submits a reading - CSV or<br/>messy free-form field notes] --> EP
    R[Geologist: taps Approve/Reject<br/>in Telegram] --> EP

    subgraph Runtime["AgentCore Runtime (app.py)"]
        direction TB
        EP[entrypoint: routes by payload shape]
        EP -->|csv_text| PIPE
        EP -->|field_notes| P0
        EP -->|reviewer_callback_data| CB

        P0[parse_field_notes<br/>Strands Agent + Bedrock -<br/>extracts rows from free-form text,<br/>genuinely load-bearing] -->|extracted rows,<br/>re-validated, not trusted directly| PIPE

        subgraph PIPE["Deterministic pipeline - no LLM in this path (Requirement 6)"]
            direction TB
            P1[parse_ves_csv] --> P2[interpret_geoelectric_layers<br/>pyGIMLi inversion + H/A/K/Q]
            P2 --> P3[flag_risk<br/>leachate/saline/hydrocarbon/depth]
            P3 --> P4[evaluate_gate<br/>confidence + risk -> auto_file/escalate]
            P4 -->|auto_file| P5[draft_siting_report]
            P4 -->|escalate| P6[save_pending + send Telegram]
        end

        CB[process_reviewer_callback] --> P7[load_pending -> draft_siting_report<br/>with ReviewerDecision]

        P5 & P7 -->|only for a filed Report| P8[summarize_report<br/>Strands Agent + Bedrock -<br/>plain-language narration only]
    end

    P2 & P3 & P4 & P5 & P6 & CB & P8 -.->|OTEL spans:<br/>station_id, curve_type, confidence,<br/>risk_flags, gate_decision, reviewer_approved| OTEL[(OTEL spans<br/>-> CloudWatch via ADOT)]

    P3 <-.->|region_history| MEM[(Region history store<br/>local JSON now,<br/>AgentCore Memory in production)]
    P6 <-.-> PEND[(Pending case store<br/>same pattern)]
    P6 --> TG[Telegram Bot API<br/>escalation message + Approve/Reject]

    P8 --> OUT[Output: filed report + plain-language<br/>summary for the field worker]
    OUT --> U

    subgraph AWS["AWS services"]
        Bedrock[Amazon Bedrock - Claude Haiku 4.5,<br/>real live calls via Strands -<br/>field-note extraction + report narration]
        AgentCoreRuntime[AgentCore Runtime - hosts app.py]
        AgentCoreMemory[AgentCore Memory - region history, production]
        CloudWatch[CloudWatch - OTEL trace export via ADOT]
    end

    P8 -.-> Bedrock
    P0 -.-> Bedrock
    Runtime -.->|deploy path| AWS
```

## Why the gate isn't an agent tool

`evaluate_gate` and `draft_siting_report` are never exposed to a
Strands agent as callable tools. Requirement 6 says that logic must be
"enforced in code, not left to the model's judgment alone" - so it
runs as plain orchestration code in the Runtime entrypoint instead.
The parse/interpret/flag_risk pipeline needs no LLM call at all and is
fully testable locally.

Two places a Strands agent genuinely runs, with very different
authority:

- `parse_field_notes` (`tools/parse_field_notes.py`) is genuinely
  load-bearing - what it extracts from a field worker's free-form
  notes determines what gets interpreted downstream. It's still
  Requirement-6-safe: every row it proposes is independently
  re-validated by the exact same deterministic parser (`parse_ves_csv`)
  that typed CSV input goes through, so a hallucinated or malformed
  row is rejected the same way a bad CSV row would be. The model
  proposes structure; it never bypasses validation.
- `summarize_report` (`tools/summarize_report.py`) only narrates an
  already-filed report in plain language for a driller or NGO field
  worker - it has no tools and cannot change the gate decision, risk
  flags, or any report field.

Both were added after an audit found `strands-agents` was a
declared-but-unused dependency - the first for a real, load-bearing
capability gap (drillers don't submit clean CSV), the second to close
the audit finding directly while staying inside Requirement 6.

## Components

| Layer | Now | Production path |
|---|---|---|
| Interface | CSV payload, or free-form field notes, to the Runtime entrypoint | Same, or a thin form/email-forward wrapper |
| Orchestration | `app.py` - deterministic pipeline + reviewer-callback handler | Same, deployed via `agentcore launch` |
| Field-note extraction | Strands Agent, Claude Haiku 4.5 via Amazon Bedrock (`tools/parse_field_notes.py`) - genuinely load-bearing, output independently re-validated | Same |
| Interpretation | pyGIMLi (real inversion), H/A/K/Q classification | Same |
| Risk logic | Fixed + region-relative thresholds (see flag_risk.py calibration notes) | Same, thresholds refined with more regional data |
| Region history | Local JSON (`agent/memory_store.py`) | Amazon Bedrock AgentCore Memory, same interface |
| Pending cases | Local JSON (`agent/pending_store.py`) | Same swap |
| Reviewer interface | Telegram Bot API (message construction real; live send untested, no bot token available) | Same |
| Report narration | Strands Agent, Claude Haiku 4.5 via Amazon Bedrock (`tools/summarize_report.py`) - narrates an already-filed report only, no tools, cannot alter the gate decision | Same |
| Observability | OTEL spans with decision-path attributes, verified locally via in-memory exporter | CloudWatch via ADOT (`aws-opentelemetry-distro`), auto-wired by AgentCore Runtime |
