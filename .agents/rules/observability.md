---
paths:
  - "quickread/**"
  - "main.py"
---

# Telemetry in app code (specs/006-observability-evals/contracts/telemetry.md)

- Spans: the Lambdas (ADOT layer) and the runtime (`opentelemetry-instrument`) trace every AWS SDK call and
  every Bedrock `Converse` call already. Do not wrap those by hand.
- `agents.run` writes `invoke_agent {agent}` and `execute_tool {tool}` spans with GenAI attributes. A new agent
  goes through `agents.run` with its own `agent=` name and the runtime `session_id`; a new tool error type that
  should be shown to the model must also be caught there so its span gets an error status.
- `opentelemetry` is imported inside `agents.run` on purpose: the Lambda zip does not ship OpenTelemetry (the
  ADOT layer does). Never import it at module level in code the Lambdas load.
- Metrics: `obs.emf({"Name": value}, units={...}, prop=...)` prints one EMF line (namespace `QuickRead`). Add the
  metric to `contracts/telemetry.md`, and to the dashboard/alarms in `infra/observability.tf` if it matters.
- Use `logging` for JSON logs. Keep application logs, spans, metrics and the live ledger free of
  credentials, reader and session IDs, prompts, responses, private text and signed links.
  Use error types and stable codes. Keep Bedrock invocation logging and ADOT content capture off.
- Telemetry must never fail a run: no network calls for metrics, no exceptions from instrumentation paths.
- Tests: spans with the in-memory exporter (`tests/test_obs.py`), EMF lines from captured stdout.
