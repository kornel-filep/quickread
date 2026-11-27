# Data model: Judge agreement

Ledger suite `judge_agreement`, one object per run, `dt` = the run's day ([contracts/ledger.md](contracts/ledger.md)).

- **Story record**: `subject` story url, `passed` = owner and judge agree, `detail` = judge's reason (≤ 300 chars),
  `metrics.owner` / `metrics.judge` = 1 for 👍 / useful, 0 otherwise, `judge_model`, `prompt_hash`. A story the judge
  gave no verdict for: `passed` null, `codes` `["no_verdict"]`, no `metrics.judge`.
- **Summary record**: `subject` `agreement`, `score` = kappa (null when undefined), `detail` = note, `metrics`:
  `n`, `agreement`, `kappa`, `kappa_low`, `kappa_high` (absent when undefined), `both_up`, `owner_up_judge_down`,
  `owner_down_judge_up`, `both_down`, `owner_up_rate`, `judge_up_rate`, `no_verdict`.
- **Input**: rating items `pk FEEDBACK, sk <day>#<item>` (specs/007-digest-feedback) and topics `pk TOPIC`; the
  story's summary comes from the stored digest.
