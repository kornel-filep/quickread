# Quickstart: validate the run comparison

## Offline

```bash
UV_PYTHON=3.13 make check          # includes pytest (tests/test_qa.py) and the web tests (web/qa/src/App.test.tsx)
```

Expected: the self-judged run request is accepted (201); the web tests cover selection, the comparison, mixed eval sets,
judges and the self-judged form.

## Deployed (after the merge deploys the QA app)

1. Open https://quickread-qa.kfilep.me/runs and sign in.
2. Start a ranking run with model = judge (same id in both); Start run is enabled and the run finishes with results.
3. Tick two finished runs, press Compare (2): the set-up table marks the differing rows, each shared metric shows two
   bars, and metrics only one run has show "not run".
4. Pick "Met / missed differs": only metrics where the runs disagree remain.
5. Reload the page: the same comparison appears.
