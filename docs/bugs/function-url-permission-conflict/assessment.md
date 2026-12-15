# Bug Assessment: First deploy fails on the web Function URL permission

- **Slug**: function-url-permission-conflict
- **Created**: 2026-11-26
- **Source**: pasted text (first live `tofu apply` in account 356926350661, eu-central-1)
- **Verdict**: valid
- **Severity**: high (a fresh deploy cannot complete)

## Report

```
Error: adding Lambda Permission (quickread-web/FunctionURLAllowPublicAccess): ... 409 ...
ResourceConflictException: The statement id (FunctionURLAllowPublicAccess) provided already exists.
  with aws_lambda_permission.web_url, on main.tf line 310
```

## Symptom

`tofu apply` on an empty account creates 27 of 28 resources and fails on `aws_lambda_permission.web_url`.
Expected: the apply completes and the web URL is publicly reachable (the app does its own auth).

## Reproduction

1. Bootstrap per `infra/README.md`, `make build`, `tofu init`, `tofu apply` in a fresh account.
2. The apply fails with the 409 above.

## Suspected Code Paths

- `infra/main.tf` `aws_lambda_permission.web_url` — adds a statement with the Sid that Lambda now writes itself.

## Root Cause Hypothesis

Creating a Function URL with `authorization_type = "NONE"` now makes Lambda add the
`lambda:InvokeFunctionUrl` statement `FunctionURLAllowPublicAccess` to the function policy on its own
(confirmed with `aws lambda get-policy` after the failed apply). The explicit resource then adds the
same Sid and conflicts. The second statement (`FunctionURLAllowInvokeAction`, `lambda:InvokeFunction`)
is not auto-added; tofu created it without conflict. Confidence: high.

## Proposed Remediation

**Preferred**: delete `aws_lambda_permission.web_url`; keep `web_invoke`. Lambda owns that statement now.

**Alternatives**:
- Rename the Sid: two identical grants in the policy, and a stray auto-added one tofu does not know about.

**Files likely to change**: `infra/main.tf`

**Tests to add or update**: the mocked `tofu test` cannot see AWS-side behavior; verification is a live
`tofu apply` that completes and an unauthenticated GET of the web URL that reaches the app (login page,
not a Lambda 403).

## Risks & Considerations

- If an older account/region does not auto-add the statement, the URL returns 403 until it is added. Live check covers this account.
