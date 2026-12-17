# QuickRead for invited readers

Deliver one change for a private group of about 50 readers. Use one branch and one pull request.
The sections below describe the work in dependency order. Keep registration closed until the migration checks pass.

## 1. Establish identity and control access

- Use Amazon Cognito for email and password sign-in. Keep the QuickRead interface. Disable public sign-up.
  Bind each account to a stable, opaque ID. An email change must not change the account, its data or its role.
  The existing owner is the only administrator. Every invitation creates an ordinary reader.
- Keep the owner email in private configuration. Use the existing app password from Secrets Manager once during migration.
  Do not print it, copy it into configuration or add it to OpenTofu state. Retire the shared sign-in path.
  Replace the sign-in check in `quickread/canary.py` with a restricted synthetic check that needs no administrator credentials.
  Check existing secret access and historical state exposure. Document what the operator must protect or retire.
- Let the administrator generate, copy once, list by status and revoke random invite codes. Store only a cryptographic digest of each code.
  A code has no assigned email. It expires after seven days. The first successful verification of an available email consumes it.
  Require a valid code before sending a verification message. Limit attempts and email sends.
  Handle concurrent verification, retries and abandoned registration without orphan access or loss of the code.
- Collect a preferred first name, email and password. Verify the email before access. Verify a replacement email before switching.
  Use the verified address for password recovery. Apply current password and session guidance, allow password managers and avoid account disclosure in errors.
  Check the [NIST guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) for password-only accounts.
- Require authenticator enrollment for the administrator before access. Make it optional for other readers.
  Support Apple Passwords, Google Authenticator and 1Password with a QR code and setup key. Verify the first code.
  Show single-use recovery codes once. Store only hashes. Require fresh authentication to replace the set.
  Test recovery after loss of a device and require secure re-enrollment. Document emergency administrator recovery outside the reader app.
  Verify the recovery path against [Cognito authenticator enrollment](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-mfa-totp.html).
  Do not treat a recovery code as a normal authenticator code or issue a full session before recovery completes.
- Check the account, session and role on the server for each request. Protect cookies and state changes against cross-site attacks.
  Revoke sessions on suspension, deletion, password recovery and sign-out from all devices. Reject legacy cookies.
  Keep the separate QA app and its sign-in independent of reader credentials.

## 2. Isolate data and migrate the owner

- Inventory DynamoDB keys and indexes, S3 objects and versions, S3 Vectors, chat and agent sessions, caches, exports and evaluation records.
  Derive the reader ID from the authenticated session or a trusted job. Never accept ownership from a URL, form field, model or tool argument.
  Reject missing or inconsistent identity. Do not fall back to the owner.
- Scope every read, search, write, undo, delete, lock and media authorization to one reader.
  Test this boundary in the web API, the AgentCore entry point and tools, scheduled handlers and data access functions.
  Filter vector searches by owner before selecting results. Isolate warm Lambda invocations and browser caches across sign-ins.
  Share only public article data. Keep personal selection, summaries, follows, corrections and repeat detection private.
  Require the correct reader to sign in before applying an email rating. Reject old anonymous links.
- Use encryption in transit and at rest, private storage, short media access periods and least-privilege IAM.
  Check the deletion and restore behavior of each store. Prevent a restore from reactivating a deleted account.
  Manage resources in OpenTofu. Include the deployment role, PR stack, permissions boundary and mocked plan tests.
- Build a repeatable migration with a dry run, backup, safe pause for writes and scheduled jobs, verification and rollback instructions.
  Preserve the owner's topics, exclusions, change history, digests, ratings, preferences, ranking mode, comparisons, follows,
  story timelines, semantic memory, pictures and audio. Skip owner onboarding. Preserve English defaults.
  Compare counts and content, references, media access and ranking results. Test interrupted and repeated runs.
  Keep legacy data inaccessible to other readers, including during rollback.
- Require verified migration, successful administrator MFA and isolation checks before opening invitations.
  A failed check must leave registration closed. Do not run a production migration as part of a test or PR.

## 3. Give readers and the administrator separate controls

- In Settings, support name, verified email, password, MFA, recovery codes, sign-out everywhere, languages,
  email delivery, podcast generation, product improvement consent, repeat calibration and account deletion.
- Require fresh authentication for deletion. Stop access and jobs immediately. Delete private data from active stores
  within 24 hours, including media, vectors, pending jobs and identifiable evaluation contributions.
  Retry and alert on failures. Let encrypted backups expire. Keep existing expiry periods for temporary data.
- Add an administrator-only page to QuickRead for accounts, invitation status, suspension, reactivation,
  initiating password recovery, aggregate use, estimated costs and delivery health.
  Suspension retains data and stops access, generation and delivery. Prevent removal or suspension of the sole administrator.
  Provide no impersonation, password access or inspection of another reader's private content.

## 4. Localize the reader and expand coverage

- Detect English or Hungarian on first visit. Use English when the browser has no supported preference.
  Let readers change the interface language, source languages (English, Hungarian or both) and written digest language independently.
  Use the interface language for account screens, account messages and chat. Use the digest language for the briefing.
  Keep administration and QA in English.
- Preserve existing feeds. Add English coverage for world news, business, science, health, culture, environment, sports and entertainment.
  Include Hungarian feeds from [Telex](https://telex.hu/rss), [HVG](https://hvg.hu/rss) and [24.hu](https://24.hu/feed/).
  Check the actual deployment configuration as well as examples.
  Validate feed URLs, redirects and content. Respect source access limits. Preserve links to the original reporting.
- Update collection, topic identifiers, matching, exclusions, ranking, story updates, corrections, fallbacks, prompts and validation.
  Test accents, Hungarian suffixes, translated numbers and claims, duplicate coverage across languages and malicious article instructions.
  Keep grounding and source checks in both languages. Never silently substitute unverified translations.

## 5. Make the first visit useful

- Follow `docs/design/README.md` and the approved mockups. Use existing controls, typography, theme and Motion.
  Aim for a resumable flow of less than three minutes. Welcome the reader by name.
  Give selections immediate feedback. Use short fades and small movements between steps. Keep focus predictable.
  Respect reduced motion. Check both themes, phones, desktop, touch, keyboard, large text and Hungarian text length.
- Offer topics and free-text interests and exclusions. Require at least one interest.
  Show recent coverage and suggest alternatives when matches are scarce. Never broaden interests without approval.
- Offer five recent real headlines, then five more on request. Adapt local selection after each response.
  Allow more like this, less like this, skip and stop. The whole exercise is optional.
  Use fewer items when necessary. Do not invent headlines or call a model for each reaction.
- Show an editable summary. Apply only confirmed preferences through the existing topic rules and history.
  A negative vote alone cannot create a lasting exclusion. Keep blind comparisons separate from calibration and learning.
  Let readers repeat calibration without losing history. Keep chat for ongoing topic edits.
- Show email, English podcast and product improvement choices separately. Start a full digest immediately after confirmation.
  Show progress and an honest empty state. A retry or repeated calibration must not create another digest for that day.
  Enable bounded personalized ranking for new accounts. Retain pause and reset controls.

## 6. Publish and deliver independently

- Collect public articles once and reuse them. Run bounded, independent jobs per active reader at 07:00 Europe/Budapest.
  Use the same publication path for onboarding and scheduled jobs. Enforce one digest per reader per local day across retries and races.
  A single failure must not block other readers. Limit costly interactive work. Keep aggregate budget alerts without automatic shutdown.
- Confirm web publication, history, learning and repeat suppression independently of SES. Send at most one briefing per reader per day.
  Email defaults to on. Include unsubscribe in each briefing. Check preferences again before sending.
  Keep security messages independent and operational alerts with the owner. Verify SES recipient eligibility before rollout.
- Podcast generation defaults to off, including the first digest and migrated account. One switch controls the deep dive and narration fallback.
  When off, skip the podcast model and Polly. Omit audio links, failure messages and false alarms. Preserve access to old recordings.
  When on, use English audio only, even for Hungarian text. Validate all spoken content in English, including corrections and fallback text.
  If safe English audio is unavailable, publish the written digest without audio. Keep the existing Polly provider.

## 7. Protect privacy in operations and evaluation

- Follow ADRs 0005 and 0006. Keep product improvement unchecked by default. Explain the choice at calibration and allow withdrawal in Settings.
  Use only consented structured calibration responses, story ratings and blind comparisons for shared evaluation.
  Exclude identity, chat and free text. Remove identifiable contributions on withdrawal. Keep personal learning independent.
- Audit the judge, agreement reports, feedback drafts, quality ledger, dashboards, traces, error messages and model logs.
  Stop production prompt and response logging. Document the account and region impact of the Bedrock setting.
  Keep useful aggregate diagnostics and cost alerts. Exclude credentials, private content and identifying labels.
  Check the effect of small groups on privacy. Do not send reader data to an additional provider.

## 8. Verify before handoff

| Area | Evidence required |
| --- | --- |
| Identity | Test two readers and one administrator. Exercise simultaneous code redemption, expiry, revocation, email change, password reset, MFA enrollment, recovery code replay and session revocation. |
| Isolation | Use identical days, URLs, topics and item positions. Try cross-account access through APIs, tools, jobs, links, media, caches, search and QA. Check that failed requests reveal no private data and make no changes. |
| Migration and lifecycle | Rehearse on synthetic legacy records. Interrupt, resume, verify and roll back. Test the closed registration gate, suspension during a run, deletion retries and backup restore safeguards. |
| Delivery | Simulate 50 readers, retries, one failing reader, no matches, an onboarding race, daylight saving changes and all email and podcast combinations. Check actual recipient selection and skipped calls. |
| Consent | Prove that opting out blocks shared evaluation and exports. Withdraw consent and check removal. Check telemetry with synthetic private markers. |
| Language and design | Test English, Hungarian and mixed sources. Add synthetic golden cases for chat, selection, summaries, corrections, exclusions and injection resistance. Check onboarding in a browser with and without motion. |

Update the one-reader and English-only instructions, design guide, setup documentation, tests, fixtures and evaluation contracts in the same change.
Read path rules before editing. Keep evaluation thresholds intact. Run focused tests, `make check` and Ponytail review.
Report local, mocked, browser and live evidence separately. Run authorized live evaluations when available. State any gaps.
Open one draft PR for owner review. Check CI, the live eval gate and temporary stack cleanup. Resolve must-fix findings.
Include a migration and rollback runbook, deployment prerequisites and a list of checks that require production access.
Leave merge, production changes and real invitations to the owner.
