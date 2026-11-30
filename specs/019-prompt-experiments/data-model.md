# Data model: Prompt experiments

No new store. Additions to existing records:

## Run (CodeBuild build, specs/016 data-model.md)

| Field | Source | Notes |
|---|---|---|
| `label` | env `LABEL` | optional, 1..80 printable characters, set only when given |
| `edited_prompts` | env `PROMPT_AGENTS` | comma list of agent names whose prompt was overridden; `[]` when absent |
| (internal) | env `PROMPTS_KEY` | `prompts/<64 hex>.json` in the QA bucket; set only with overrides |

## Prompt override file (`s3://quickread-qa-<acct>/prompts/<sha256>.json`)

`{"<agent>": "<prompt text>", ...}`; agents ⊆ `digest`, `podcast`, `topics`; only prompts that differ from production;
key = sha256 of `json.dumps(overrides, sort_keys=True)`. Written by the QA Lambda, read by the build. Kept (bytes).

## Live report (`evals/live.py --report`, specs/006 data-model.md)

| Field | Notes |
|---|---|
| `prompts` | `{"digest": str, "podcast": str, "topics": str}`: the system prompts the agents ran with |
| `edited_prompts` | sorted agent names overridden with `--prompts` (`[]` for production prompts) |
| `usage.tokens` | now also lists Claude model ids (agents and judge) |

## Ledger record (specs/010 contracts/ledger.md)

`prompt_hash` (existing optional field) on every `golden_live` record of a report with `prompts`: first 12 hex of
sha256 over `json.dumps(prompts, sort_keys=True)`.

## Validation (QA API)

- `prompts`: object; each key in the agent list, each value a string with non-whitespace text, ≤ 20,000 characters.
- With any prompt edited (after dropping overrides equal to production): at least one live suite.
- `label`: string, ≤ 80 characters, printable (no control characters); blank means none.
