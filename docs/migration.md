# Change to reader accounts

Use this procedure on the existing installation. Use a private operator terminal.
Run commands from the repository root in an authenticated, short-lived AWS session.
Use the reviewed commit and the correct AWS account and region. Disable shell traces and SDK debug logs.
Do not paste state, plans, credentials, email addresses, tokens, object names or reader data into a ticket or log.

**A merge to main can deploy automatically. Prepare the maintenance window before you merge.**
The pull request deploys only a temporary evaluation stack. It does not migrate any data.
Use [infrastructure setup](../infra/README.md) for the backend and provider configuration.

## Data inventory

| Store | Treatment |
| --- | --- |
| DynamoDB | Keep the old `pk` and `sk`. Copy each private partition to `<kind>#<reader ID>`. Keep the sort key, data and expiry. The table has no secondary indexes. Stop for an unknown partition or index. |
| Catalogue and history | Copy `TOPIC` and `HISTORY` with versions, exclusions, categories and undo records. Compare ranking on the saved digest items in catalogue order. |
| Digests and stories | Copy `DIGEST`, `FEEDBACK`, `FOLLOW` and `SEEN`. Keep timelines, earlier coverage, rating reasons and references. Check the URL at each rated item position. Stop for a pending digest. |
| Personal learning | Copy `LEARNING`, `LABEL`, `RANKING` and `BLIND`. Preserve the ranking mode and history. Keep prior ratings private. |
| S3 media | Inventory original audio and image versions and deletion markers. Copy the current objects into `audio/<reader ID>/` and `images/<reader ID>/`. Keep pictures from an earlier rebuild under distinct names. Update the digest references. Compare content hashes and check signing. Keep prior versions at the original keys. |
| S3 Vectors | Keep the original index. Copy the data and metadata under `<reader ID>/<URL hash>`. Include the ID in filterable metadata. Verify each vector. Filter before nearest-neighbor selection. |
| Public feeds | The dispatcher replaces `feeds/current.json.gz`. It contains no reader choices. Previous versions expire after one day. |
| Accounts | Cognito holds passwords and authenticators under opaque usernames. DynamoDB holds verified addresses, roles, preferences and a hashed lookup key. Store hashes of invitations, verification codes, session tokens and recovery codes. The MFA setup record holds a short-lived access token for verification. Restrict its table access. |
| Temporary data | Expire sessions, challenges, throttles, one-use chat grants, job locks and drafts. Check expiry in code. Physical removal by DynamoDB TTL can lag. Reject old cookies and anonymous links. Discard old runtime conversations. Sign out and close old tabs. |
| Logs, QA and exports | Restrict old state versions, model logs, quality objects, Athena results and local feedback drafts to the operator. Old records can contain private text. Keep them out of evaluation. Remove obsolete local exports after the retention review. The web role cannot read the ledger. QA has its own secret and cannot read reader tables. |
| Erasure | The hourly worker removes deleted accounts, all media versions, vectors and private partitions. Keep empty `erased/<reader ID>` markers independently of DynamoDB backups. Never reuse an ID or replace these markers during a restore. |

Use TLS and private AWS storage. Verify encryption, public access blocks, table recovery, media versioning and deletion protection.
Keep the original data and backups inaccessible to runtime roles. Keep the state bucket private, encrypted and versioned.
The previous configuration put the web password and cookie key in state. Removing the resources from current state
does not remove old versions. Treat all versions as secret. The new state includes a confidential Cognito client secret.
Restrict state and backup access, audit readers and set an approved expiry for obsolete copies.

## Email in the SES sandbox

Keep SES in the [sandbox](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html).
Send only to an eligible address. The regional limit is 200 messages in 24 hours and one per second.
The app and daily jobs reserve slots 1.5 seconds apart in one DynamoDB record.
Each job can wait up to 15 seconds for a slot. The job checks the remaining SES quota before delivery.
If a delay uses more than half a second, the job requests a new slot.
A full quota or a delivery failure leaves the digest on the web. Do not retry an uncertain delivery.
The quota includes other senders in the same AWS account and region.

For the web and daily roles, check `ses:SendEmail` on the sending domain and the verified recipient identity.
Require the exact QuickRead `ses:FromAddress` for both resources. Deny a different sender.
A successful simulator message does not test the permission for a verified recipient.
Confirm one intended delivery with the recipient. Do not send another copy of a stored digest if the result is unknown.

1. Enter a valid invitation or confirm a change of address in Settings.
   For a new address, Amazon sends an [identity verification link](https://docs.aws.amazon.com/ses/latest/APIReference-V2/API_CreateEmailIdentity.html).
   Amazon adds the address as a sending identity in this AWS account. The app roles can send only from the QuickRead sender.
   Accept only a request that you started. Amazon controls the language of this first message.
2. Open that link. Return to the app and select **Request QuickRead code**.
   If a QuickRead code arrived directly, use it. A code expires after 15 minutes.
   The Amazon link alone cannot create a reader, change an account or redeem an invitation.
   Password recovery uses only the existing verified address.
3. The web role tags new identities with `Project=quickread-reader`.
   The hourly job removes unused addresses with this tag after 22 hours. A new request can then start again.
   The job also removes these identities after a reader changes the address or deletes the account.
   It leaves other SES identities and the configured owner identity intact.
   During restore, reconcile the recipient records against the current tagged identities and account addresses.

## Before the maintenance window

1. Rehearse on synthetic data. Run `make check`, then check the PR evaluation and stack removal.
   Use `tests/test_migrate.py`, `tests/test_delivery.py`, `tests/test_isolation.py` and
   `tests/test_accounts.py` for interruption, recovery, delivery and isolation cases.
2. Apply the reviewed [deployment roles](../infra/README.md#deploy-from-github-every-merge-to-main) from `infra/ci`
   with the separate CI state. Check the deployment policy, its identity policy attachment and the PR boundary.
   The deployment role cannot create reader accounts or read the old web password through Secrets Manager.
   Protect the role because it can still read state and change application code.
3. Check the owner address in private `terraform.tfvars` and the GitHub `TFVARS` secret.
   Use the same verified address for `EMAIL` during migration. Do not put a password in either file.
   Check the version and access policy of `quickread/web` without retrieving the value.
   Confirm that the administrator controls the address and still knows the current app password.
   Use only public feeds. Do not put subscriptions, access tokens or credentials in feed URLs.
   The collector uses the feed host as the source name. It omits invalid article links and links over 2,048 bytes.
4. Check SES sending, the verified owner address, sender verification, DKIM, quotas, bounces and suppression.
   Use the sandbox procedure above. Leave admission closed until the identity and delivery checks pass.
   Confirm the alarms subscription. Check Lambda concurrency for five workers and the unreserved capacity.
   Check model, guardrail, embedding, Polly and SES quotas and costs for the group.
5. The deployment removes [Bedrock invocation logging](https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html)
   in the account and region. Review the effect on other workloads. Check every region used for inference.
   If a workload needs raw model logs, isolate the workloads before onboarding readers.
   Keep the approved model providers. Review the separate learning model and its cost alert.
6. Review a private OpenTofu plan. Keep the current database, buckets, index, web secret and hosted zone.
   The three `removed` blocks forget the old password generator, cookie key and managed secret version.
   They must leave the stored value intact. If refresh needs access to a legacy version,
   use an authorized operator for that first state change. Never give the new deployment job the old password.
   Record the previous revision, backup identifiers and recovery owner outside this repository.

## Pause and copy

1. Prevent calls to the old web and daily functions. Stop the old schedules, canary and manual invocations.
   Use a maintenance window outside the morning run. Temporarily reserve zero concurrent executions for
   the old writers if necessary. Check both the Function URL and CloudFront. Wait for in-flight work to finish.
   Resolve any pending email reservation against SES evidence before copying. Do not resend an uncertain delivery.
   The old code does not check the new pause flag.
2. Deploy the reviewed version in the maintenance window. Wait for all application, agent and QA updates.
   The new code checks the migration record and table ID. A missing record keeps reader requests and jobs closed.
   Keep the schedules and access under operator control until verification. Check that the old app cannot serve requests.
   [Wait 15 minutes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/manage-versioning-examples.html) after you first enable S3 versioning. Check the new pool, web origin, IAM grants and secret identifiers.
3. Use a separate, temporary migration role. It needs access to the named table and its backups, the media bucket
   and versions, the story index, the two migration secrets and the new pool. Permit read of the legacy value
   and write of the synthetic secret only. The dry run needs no secret, mail or Cognito access.
   For `open`, permit `ses:GetAccount`, `ses:GetEmailIdentity` for the owner and `bedrock:GetModelInvocationLoggingConfiguration`.
   These checks read service settings. They do not send mail or run a model.
   Install locked dependencies with `uv sync --locked`. The AWS SDK needs an input session it can use.
   Use an AWS profile with short-lived credentials. Keep login support packages out of deployment bundles.
4. Load the reviewed identifiers. Use Bash with `jq` and an initialized main OpenTofu backend.
   The output contains identifiers only. Enter the private owner address at the prompt.

```bash
set +x
while IFS='=' read -r key value; do
  export "$key=$value"
done < <(tofu -chdir=infra output -json migration | jq -r 'to_entries[] | "\(.key)=\(.value)"')
export AWS_DEFAULT_REGION="$AWS_REGION"
read -rs -p "Verified owner address " EMAIL
export EMAIL
printf '\n'
uv run python -m quickread.migrate dry-run
```

5. Check the counts against the inventory. Stop if anything is missing or unexpected.
   Use one operator. Run each step separately. Continue only after success.

```bash
uv run python -m quickread.migrate pause
uv run python -m quickread.migrate copy
uv run python -m quickread.migrate verify
unset EMAIL
```

`pause` records permanent, random IDs for the administrator and monitor.
`copy` waits for an on-demand DynamoDB backup. Record its ARN from the protected migration record.
The copy leaves originals intact. It never replaces a different target record.
If interrupted, keep the app paused. Check the cause, then repeat `copy` and `verify` with the same configuration.
A mismatch needs investigation. Do not force the verified flag, overwrite records or remove the migration record.
A successfully verified installation can receive new data. Do not recopy over it.

`verify` compares records, counts, references, ranking, media and vectors.
It provisions the owner with the current password directly from Secrets Manager.
It uses [a permanent Cognito password](https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_AdminSetUserPassword.html)
and suppresses the provider invitation. It creates a separate restricted monitor.
The owner retains English, daily email and the previous ranking mode. Onboarding is complete.
Podcast generation and product improvement start off. Verification enables the new app. Admission stays closed.

## Before opening registration

1. Confirm that the application uses the expected new table ID. Restore the normal function limits and schedules
   through the reviewed infrastructure. Allow the administrator to sign in through the configured HTTPS origin.
   Verify that the old password alone cannot grant access. Complete [TOTP enrollment](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-mfa-totp.html).
   Use Apple Passwords, Google Authenticator or 1Password. Save the recovery codes offline.
   Sign out, then sign in again with a fresh code. Confirm that only this account is an administrator.
2. Check the original topics, history, exclusions, ranking mode, feedback, blind comparisons, follows,
   corrections and archived media in the app. Open a picture and play an old recording. A generated signature
   alone does not prove that the deployed web role can read the object. Check that the synthetic monitor can
   only list an empty digest history and sign out. Verify the canary, independent QA sign-in and alerts.
3. Refresh the public feed snapshot once before the first registration. This event does not enqueue a reader.
   Use a private temporary directory. Check the function result and the article count.

```bash
aws lambda invoke --function-name quickread-dispatch --cli-binary-format raw-in-base64-out \
  --payload '{"refresh":true}' /dev/stdout
```

4. Use synthetic accounts in an isolated rehearsal environment. Exercise simultaneous invite redemption,
   verified email changes, recovery, sign-out everywhere, suspension, deletion and a restored backup.
   Check the installed pool with real authenticators. Check sign-in with a password manager and a passphrase.
   Sign in as different readers on one device. Use identical dates, URLs and story positions.
   Test old links, changed signatures, private media, vector search, chat grants and the browser back button.
   Check that a different reader cannot access or change any private item. Verify first publication and
   the next 07:00 run with all combinations of email and audio. Confirm only intended, eligible recipients.
5. Check bilingual coverage, translations, excerpts, exclusions, empty states and safe English narration.
   Verify bounded execution at the expected load. Inspect trace attributes, logs, QA, exports and alarm dimensions
   with synthetic markers. Require no secrets, signed links, reader labels or private content.
   Confirm that the raw model logging configuration is absent and review service-created log retention.
   See [observability setup](../infra/README.md#observability-specs006-observability-evals).
6. Plan to revoke the temporary role after the operation. Restrict or retire the legacy value after the rollback window.
   Rotate the migrated password through Settings because historical state contains it. Keep the new one out of state.
   Record the expiry of the manual backup. An on-demand backup needs explicit retirement.

If any check fails, keep registration closed. After all checks pass, the owner can attest to the isolation tests.
This command also checks the sole administrator, the registered factor in Cognito and the empty monitor.
It checks [SES sending and the available quota](https://docs.aws.amazon.com/ses/latest/APIReference-V2/API_GetAccount.html).
In the sandbox it also checks the administrator's verified address.
It requires no [model invocation logging configuration](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_GetModelInvocationLoggingConfiguration.html) in the Bedrock region.
It closes registration before it checks these conditions. It does not send an invitation.

```bash
uv run python -m quickread.migrate open --isolation-checked
```

Only then use **Administration** to create a code. Copy it once and share it privately.
Use `uv run python -m quickread.migrate close` to stop new registrations without interrupting existing readers.
Revoke outstanding codes before reopening if they must no longer work.

## Rollback and restore

- **Before first opening**, run `uv run python -m quickread.migrate rollback`.
  It closes access and checks that no additional account exists. It preserves the original and copied records.
  It does not roll back infrastructure. Save any changes made since verification.
  Prefer repair in the paused installation. If the owner needs the old version, restore an isolated,
  operator-only installation from the original records and media. Use the original unscoped vectors only.
  Keep network access restricted. Do not reconnect shared login, old cookies, anonymous ratings or logging to the public endpoint.
- **After first opening**, rollback to shared credentials is unsafe. Run `uv run python -m quickread.migrate pause`.
  Wait for jobs to finish. Preserve a new backup. Repair the code or restore a compatible multi-reader release.
  Verify the table, pool, storage, email and job controls before `uv run python -m quickread.migrate resume`.
  A resume keeps admission closed. A new opening requires all checks again.
- **After a table restore**, use an isolated environment. A [DynamoDB restore](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/pointintimerecovery_restores.html)
  has a new table ID. Keep the original media bucket and erasure markers. Stop old workers.
  Set `TABLE_NAME` to the restored table. Check encryption, keys, TTL, backup settings, deletion protection,
  IAM grants and all pending deletions. Reconcile requests since the backup, including deletions that preceded the next hourly job.
  Run `pause` and then `uv run python -m quickread.migrate reconcile` against the restored table.
  This step can delete real data. Confirm the target and erasure record before the operation.
  It removes marked accounts, pending codes, sign-in proofs, chat grants and sessions. It invalidates recovery codes,
  links and consent, disables ordinary readers and checks the owner factor. Keep the table paused on any failure.
  Reconcile the deployed table reference in OpenTofu. Check every retained address, status and Cognito identity
  against current private records before reactivation. Check media and vector consistency separately.
  Use `resume`, replace recovery codes through fresh authentication and repeat the admission checks.

## Recovery and erasure

- For a lost password, send a code to the verified address. A password reset revokes sessions and keeps MFA.
  For a lost authenticator, use the password and one unused recovery code.
  Set up a new authenticator before access. If interrupted, use another unused code.
  A reader can replace the set after fresh authentication.
- For loss of **all administrator factors**, use the protected AWS operator account outside QuickRead.
  Verify the owner's identity and control of the current address independently. Pause access, restrict the endpoint
  to the owner, drain work and make a backup. Check that the migration record points to the sole administrator.
  Disable the old software token preference on that Cognito ID. With a conditional account update,
  increment the session epoch and revision, clear recovery codes and pending enrollment,
  and set `mfa` and `recovering` to false. Keep the same ID, address and role.
  Resume with admission closed. Reset a lost password through the verified email.
  Require a new factor at sign-in. Test it and replace the recovery codes before restoring normal access.
  Audit the intervention without storing codes or credentials. Never issue an administrator session by hand.
- A deletion request blocks new access and work immediately. The hourly cleanup waits one hour for in-flight work.
  Check `cleanup-failed`, `cleanup-job` and `cleanup-missing`. Resolve failures and rerun cleanup inside 24 hours.
  Verify the absence of the account, sessions, job data, private records, all media versions and vectors.
  A signed media URL can remain usable for up to 15 minutes. A mail system cannot recall an accepted email.
  Retain only the erasure marker and non-identifying aggregates. Let encrypted backups expire under the retention policy.
