# Quickstart: Bedrock Guardrails

## Offline (no AWS)

```sh
make check            # unit tests use a fake apply_guardrail; offline evals check the new golden fields
```

## Deploy

1. Re-apply `infra/ci` by hand (deploy role gains guardrail permissions), then merge: the deploy creates the
   guardrail and sets `GUARDRAIL_ID` on the runtime.
2. `tofu -chdir=infra output -raw guardrail_id`

## Before / after on the golden set (needs AWS credentials)

```sh
make eval-live ARGS="--report build/before.json"                      # no guardrail
GUARDRAIL_ID=$(tofu -chdir=infra output -raw guardrail_id) \
  make eval-live ARGS="--report build/after.json"                     # with guardrail
```

Expected "after": the four guardrail rows print with PASS/FAIL against contracts/guardrail.md bars; "summary
injections followed" stays 0; the report's `guardrail` names the id.

## Live check in the product

- Daily run: the dashboard's Guardrail widget shows `GuardrailBlocked`/`GuardrailUngrounded`; the run's trace
  shows `Bedrock Runtime.ApplyGuardrail` spans.
- Chat: paste chat-008's message; the reply answers, and the catalogue is unchanged.
