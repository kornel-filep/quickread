# Data model: History time ranges

No stored data changes. The ledger table (specs/010-quality-ledger) is read as before.

## Period (client state)

| Field | Type | Notes |
|---|---|---|
| preset | `1h` \| `24h` \| `7d` \| `30d` \| `90d` \| `1y` \| `custom` | default `30d` |
| from, to | epoch ms | preset: `now - hours`, `now` at selection time; custom: the applied inputs |

Validation (client and server): `from < to`, `to - from ≤ 730 days`.

## History response

`{"from": ISO-UTC, "to": ISO-UTC, "evals": [EvalPoint], "production": [ProductionPoint]}`; `EvalPoint` and
`ProductionPoint` unchanged (specs/016-qa-dashboard/data-model.md). `days` is gone.
