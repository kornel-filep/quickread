# Quickstart: validate prompt experiments

## Offline

```bash
UV_PYTHON=3.13 make check   # pytest (tests/test_qa.py, test_evals.py, test_agents.py, test_metering.py, test_ledger.py), web tests, tofu test
```

Expect: override validation and S3 hand-off (test_qa), `--prompts` applied and recorded (test_evals), Claude tokens
metered (test_agents, test_metering), `prompt_hash` on ledger records (test_ledger), prompt editor, run page prompts
and the compare diff (web tests), the two IAM statements (infra/qa tofu test).

## Live (after deploy)

1. Sign in at https://quickread-qa.kfilep.me, open Runs, start a ranking run with production prompts (run A).
2. Open "Prompts" in the form, edit the digest prompt (for example drop the "aim for 8-12" rule), label it, start
   (run B). The run list shows the label and "edited: digest".
3. When both finish, open each run page: the Prompts card shows three prompts, B's digest marked edited.
4. Tick A and B, Compare: the set-up "Prompts" row is marked differing, "Prompt changes" shows the digest diff only.
5. Check a Claude run's metrics: `eval tokens in (info)` and `eval cost usd (info)` include the Claude model.
6. Next morning: the daily digest ledger record's `prompt_hash` equals the production hash (prompts unchanged).
