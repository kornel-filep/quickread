# Data model: History chart clarity

## Ledger record (specs/010-quality-ledger) — two new optional fields

| Field | Type | Meaning |
|---|---|---|
| `op` | string | the metric's comparison: `>=`, `<=` or `==` (eval metrics only) |
| `bar` | double | the value the comparison is against |

Absent on older records, production records and failure/attack records.

## EvalPoint (history API) — gains `op`, `bar` (null when unknown)

## ProductionPoint — gains `op`, `bar` (`>=`, 0.8 for Live judge faithfulness; null otherwise)

## Source (UI)

| `source` | Label | Shape |
|---|---|---|
| `live` | Production (live judge, owner feedback, agent checks) | diamond |
| `ci` | Main (evals after each deploy) | square |
| `qa` | Manual (QA run tool) | circle |
| other / null | Other source | triangle |

## Model picks (UI state)

Ordered list of `{model, slot}`, at most 3, slots 0–2 unique. Toggle on → free slot, or replace the first entry's model
when full; toggle off → removed.
