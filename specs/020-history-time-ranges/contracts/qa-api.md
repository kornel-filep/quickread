# Contract: `GET /api/history` (replaces the row in specs/016-qa-dashboard/contracts/qa-api.md)

| Request | Response |
|---|---|
| `?from=<ISO 8601>&to=<ISO 8601>`, both with an offset (`Z` or `+01:00`); both absent = the last 30 days | 200 `{"from", "to", "evals": [EvalPoint], "production": [ProductionPoint]}`, `from`/`to` echoed in UTC (seconds) |
| one missing, unparsable, no offset, `from >= to`, or more than 730 days apart | 400 `{"error": "<reason>"}`, nothing queried |
| Athena fails or takes over 25 s | 502 (unchanged) |

Selection: `evals` = golden eval points whose record time is within `[from, to]`; `production` = per-day measures for
every UTC day from `from`'s day to `to`'s day. Session cookie required (401 otherwise), as every route.
