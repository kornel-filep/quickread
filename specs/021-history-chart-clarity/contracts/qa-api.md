# Contract: `GET /api/history` (extends specs/020-history-time-ranges/contracts/qa-api.md)

Request, errors and selection unchanged. Each `evals[]` item gains `"op"` and `"bar"` (null for records written before
this feature); each `production[]` item gains `"op"` and `"bar"` (`">="`, `0.8` for "Live judge faithfulness", null for
the other measures).
