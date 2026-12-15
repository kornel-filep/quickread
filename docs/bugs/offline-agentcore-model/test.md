# Test collection with AWS CLI login

Result: verified.

Before the fix, `make check` stopped at import with `MissingDependencyException`.
With the same profile and dependencies, pytest collected and passed all 447 tests.
To repeat the check, run `uv run pytest --collect-only -q` with an AWS login profile.
