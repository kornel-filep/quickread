# Feature Specification: Deploy QuickRead on every merge to main

**Feature Branch**: `claude/project-thread-ita8ly` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel: "Lets work on CI/CD. I want in Github for all of the merges to main to trigger a deploy
to AWS to update the opentofu state."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A merge deploys itself (Priority: P1)

Kornel merges a pull request into `main`. Without touching his own computer, the checks run, and if they
pass the new code and infrastructure are applied to the QuickRead AWS account. The run's log shows what
changed.

**Independent Test**: merge a change to `main`; the deploy run applies it and the shared state in the
state bucket reflects the new commit's resources.

**Acceptance Scenarios**:

1. **Given** checks pass on a merge to `main`, **When** the run continues, **Then** the stack is built and
   applied with no manual step.
2. **Given** checks fail on a merge to `main`, **When** the run reaches the deploy step, **Then** nothing is
   applied.
3. **Given** a pull request (not yet merged), **When** its checks run, **Then** no AWS credentials are
   available to it and nothing is applied.

### User Story 2 - Credentials cannot leak or be borrowed (Priority: P1)

The deploy authenticates to AWS with short-lived credentials issued per run. There is no AWS key stored in
GitHub. Only runs on this repository's `main` branch can obtain them, and what they allow is limited to
the resources QuickRead manages.

**Independent Test**: the deploy identity's trust only accepts this repository's `main` branch; its
permissions name QuickRead resources and cannot change the deploy identity itself.

### Edge Cases

- Two merges land close together: the second deploy waits for the first; two applies never run at once
  (the state lock also guards against a local apply from Kornel's machine at the same time). An older
  merge never applies after a newer one.
- The deploy identity does not exist yet (before the one-time bootstrap): the deploy step is skipped, not
  failed, so merging this feature does not leave `main` red.
- A deploy fails half way: the run is red, the state stays consistent (locked, versioned bucket), and the
  next merge or a manual re-run retries.
- The deploy identity's own permissions can only be changed by Kornel from his machine, never by a run.

## Requirements *(mandatory)*

- **FR-001**: Every push to `main` (a merge) MUST run the existing checks and, only if they pass, build the
  package and apply the OpenTofu stack to the QuickRead account.
- **FR-002**: The deploy MUST use short-lived credentials from GitHub's identity federation; no long-lived
  AWS keys are stored in GitHub.
- **FR-003**: The deploy identity MUST only be assumable by runs on `main` of `kornel-filep/quickread`.
- **FR-004**: The deploy identity's permissions MUST be limited to the services and resource names the
  stack manages, plus read/write of the stack's state object, and MUST NOT allow changing the deploy
  identity itself.
- **FR-005**: The deploy identity MUST be defined in OpenTofu in the repository, applied once by hand
  (documented bootstrap), and kept out of what a run can apply.
- **FR-006**: Deploys MUST NOT overlap; a later deploy waits for the running one.
- **FR-007**: Inputs that are not in the repository (state bucket location, owner email and feeds) MUST be
  supplied to the run without committing real values; the owner's settings are stored as a repository
  secret.
- **FR-008**: A deploy MUST be startable by hand on `main` (to run the first deploy right after bootstrap).
- **FR-009**: `infra/README.md` MUST document the bootstrap and the GitHub settings to set.

## Success Criteria *(mandatory)*

- **SC-001**: After the bootstrap, a merge to `main` is live in AWS within 15 minutes with no manual step.
- **SC-002**: Zero AWS access keys stored in GitHub.
- **SC-003**: Offline checks (`make check`) pass and cover the deploy identity's trust and self-protection.

## Assumptions

- No plan-on-PR job: Kornel asked for deploy on merge. A PR plan would need a second AWS identity that
  every branch (including agent branches) could assume and that can read the state, which holds the web
  password. Can be added later.
- No GitHub "production" environment or approval gate: Kornel wants every merge deployed; the merge is
  the approval. Trust is scoped by branch in AWS, so no GitHub setting is needed for it.
- The deploy runs in the existing `check` workflow as a second job, so it can wait for the checks.
- The owner's `terraform.tfvars` content (email, feeds, overrides) goes into one repository secret,
  `TFVARS`; the deploy role ARN goes into one repository variable, `AWS_ROLE_ARN`. The state bucket name
  is derived from the account at run time, so the account ID is not committed.
- Accepted risk: the deploy identity can create and edit `quickread-*` IAM roles (the stack needs that),
  so code merged to `main` could grant itself more access through such a role. The guard is that only
  Kornel merges to `main` in this private repository.
