# Quickstart: QuickRead QA dashboard

## Offline (no AWS)

```bash
make check                      # includes tests/test_qa.py, web/qa tests, the QA bundle build, tofu test of infra/qa
uv run python evals/live.py --help    # shows --only
```

## Deploy (once, before the merge: deploy role)

Kornel (or a Remote Control session with admin credentials) applies `infra/ci/` so the deploy role may manage the
CodeBuild project, the `quickread-qa-*` bucket and the `quickread-qa/terraform.tfstate` key. After the merge, the deploy
job applies `infra/qa/` after `infra/`.

## Verify live

1. `aws secretsmanager get-secret-value --secret-id quickread/qa --query SecretString --output text` → password.
2. Open https://quickread-qa.kfilep.me, sign in: the History tab shows golden eval charts (CI records since the ledger
   started) and the production charts.
3. Runs tab: pick only `ranking`, model `eu.amazon.nova-micro-v1:0`, judge Nova Pro, start. The run shows queued →
   running → passed/failed within ~10 minutes; its page lists metrics against bars and failures.
4. A second start while it runs is refused (409 message).
5. Reload History: the run's ranking metrics appear as points for Nova Micro with source `qa`.
6. Signed out, `curl -s https://quickread-qa.kfilep.me/api/runs` → 401.
