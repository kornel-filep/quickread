# Contract: `judge_agreement` ledger records (for the QA dashboard)

Same object layout and common fields as specs/010-quality-ledger/contracts/ledger.md. Read the trend with:

```sql
SELECT day, ts, judge_model, prompt_hash, score AS kappa, metrics['kappa_low'] AS kappa_low,
       metrics['kappa_high'] AS kappa_high, metrics['agreement'] AS agreement, metrics['n'] AS n,
       metrics['both_up'] AS both_up, metrics['owner_up_judge_down'] AS owner_up_judge_down,
       metrics['owner_down_judge_up'] AS owner_down_judge_up, metrics['both_down'] AS both_down,
       metrics['owner_up_rate'] AS owner_up_rate, metrics['judge_up_rate'] AS judge_up_rate, detail AS note
FROM checks WHERE suite = 'judge_agreement' AND subject = 'agreement' ORDER BY ts
```

(saved as `judge-agreement`). Story rows: `subject <> 'agreement'`; disagreements are `passed = false`.
`kappa` null = undefined (see `note`). `note` starts with `too few ratings` when n < 30.
