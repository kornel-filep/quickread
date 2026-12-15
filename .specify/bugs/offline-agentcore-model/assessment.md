# Offline test collection fails with AWS CLI login

Verdict: valid. Severity: medium.

Run `make check` with an AWS login profile and the locked dependencies.
Before pytest collects tests, the client in `tests/conftest.py` tries to load
credentials. The login provider requires the optional CRT package.
Use the local Botocore service model directly. Keep request and response validation.
