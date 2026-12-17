# Contract: `judge_agreement` ledger records (for the QA dashboard)

Same object layout and common fields as specs/010-quality-ledger/contracts/ledger.md. Read the trend with:

```sql
SELECT day, ts, judge_model, prompt_hash, score AS kappa, metrics['kappa_low'] AS kappa_low,
       metrics['kappa_high'] AS kappa_high, metrics['agreement'] AS agreement, metrics['n'] AS n,
       metrics['both_up'] AS both_up, metrics['owner_up_judge_down'] AS owner_up_judge_down,
       metrics['owner_down_judge_up'] AS owner_down_judge_up, metrics['both_down'] AS both_down,
       metrics['owner_up_rate'] AS owner_up_rate, metrics['judge_up_rate'] AS judge_up_rate
FROM checks WHERE suite = 'judge_agreement' AND subject = 'agreement' ORDER BY ts
```

Use the saved query `judge-agreement`. Keep the old `owner_*` field names for compatibility.
They now refer to the combined votes of consenting readers. Require at least three contributors per day.
Omit story rows, details and incomplete samples. A null kappa is undefined.
Treat a sample of fewer than 30 ratings as too small to interpret.
