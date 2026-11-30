# Quickstart: validate history time ranges

## Offline

```bash
UV_PYTHON=3.13 make check   # pytest (tests/test_qa.py) and the web tests (web/qa/src/App.test.tsx)
```

## Deployed (after the merge deploys the QA app)

1. Open https://quickread-qa.kfilep.me/ and sign in: Last 30 days is selected, the period line shows local times and
   "Europe/Budapest".
2. Pick Last hour: the charts reload; with no eval run in the hour the page says so.
3. Start a run on Runs, wait for it, return, pick Last hour again: its points appear at the local time it ran.
4. Pick Custom, set yesterday 00:00 to today 00:00, Apply: the period line shows that range.
5. Enter an end before the start: the inline message appears and nothing reloads.
