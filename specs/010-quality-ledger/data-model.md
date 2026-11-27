# Data model: Quality ledger

See [contracts/ledger.md](contracts/ledger.md) for the record fields, the object layout and the saved queries.

- **Quality record**: immutable, one per check result. Partitioned by `suite` and `dt` (= `day`).
- Relationships: records of one daily run share `trace_id`; records of one version share `git_sha`; `feedback`
  records join `live_judge` and `run` records by `day` (and story url in `subject`).
