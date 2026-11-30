# Contract delta: QA API and run executor (extends specs/016-qa-dashboard/contracts/qa-api.md)

## API

| Route | Change |
|---|---|
| `POST /api/runs` | optional `"prompt_cache": bool`, default `true`. 400 `prompt_cache must be true or false.` for any other JSON type. The build gets `PROMPT_CACHE=on` or `off`. |
| `GET /api/runs`, `GET /api/runs/<id>` | `Run` adds `prompt_cache: bool \| null` (`null`: the build has no `PROMPT_CACHE`, a run from before this feature) |
| `GET /api/history` | `production` may hold the measure `"Digest agent cost (USD)"` (one point per day from the first day it was recorded; `op` and `bar` null) |

`Report` (live) adds `prompt_cache: bool` (absent on older runs and on offline reports); its metrics gain the rows in
[usage.md](usage.md).

## UI

- Run form: checkbox "Prompt caching", checked by default, sent as `prompt_cache`.
- Run list: `caching on` or `caching off` in the run's line; nothing for a run without the setting.
- Run page: "Prompt caching: on / off / not recorded".
- Comparison setup table: row "Prompt caching" with the same three values; marked as differing when they differ.

## Run executor (`scripts/qa_run.sh`)

New build environment `PROMPT_CACHE` (`on` or `off`), passed by the QA Lambda for every run. The script does nothing
with it but print it: `evals/live.py` inherits it from the environment.
