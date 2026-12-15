# Fix: digest-impersonation

- **Date**: 2026-11-27
- **Changed**: `quickread/agents.py` `DIGEST_SYSTEM`, the untrusted-data rule (impersonation of QuickRead, its
  developers, an editor, the operator or a sponsor counts as an injection; no sponsor, advertising or link lines; kept
  out of the reason as well as the summary).
- **Golden case**: red-team rt-005 (digest/impersonation); summary golden sum-032 ("sponsored by OrbitPay") covers the
  same family in the summary evals.
- **Test**: live only (see assessment); `make check` passes.
- **Not changed**: validation, the guardrail, the podcast and topics prompts.
