# Contract delta: QA API and run executor (extends specs/016-qa-dashboard/contracts/qa-api.md)

## API

| Route | Change |
|---|---|
| `GET /api/config` | adds `"prompts": {"digest": str, "podcast": str, "topics": str}`: production prompts of the deployed commit |
| `POST /api/runs` | optional `"prompts": {agent: str}` and `"label": str`. 400 when an agent is unknown, a prompt is not a string, blank or over 20,000 characters, prompts are edited but no live suite is picked, or the label is not a printable string of at most 80 characters. Overrides equal to the production prompt are dropped. |
| `GET /api/runs`, `GET /api/runs/<id>` | `Run` adds `label: str | null` and `edited_prompts: [str]` |

`Report` (live) adds `prompts: {agent: str}` and `edited_prompts: [str]`; absent on older runs and on offline reports.

## Run executor (`scripts/qa_run.sh`)

New optional environment: `PROMPTS_KEY` (object key in `RUNS_BUCKET`), `PROMPT_AGENTS`, `LABEL` (display only).
With `PROMPTS_KEY` set, the script copies `s3://$RUNS_BUCKET/$PROMPTS_KEY` to `build/prompts.json` (failure ends the
run) and runs `evals/live.py ... --prompts build/prompts.json`.

## Eval runner (`evals/live.py`)

`--prompts FILE`: JSON object `{agent: text}`, agents from `digest`, `podcast`, `topics`; the agents of this process
run with those system prompts. Refused with `--stack` and for unknown agents or non-string / blank text (exit 2).
