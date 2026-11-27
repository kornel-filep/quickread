# Feature Specification: Deployed agent stacks for pull-request evals

**Feature Branch**: `claude/project-thread-4b1h5u` | **Created**: 2026-11-27 | **Status**: Draft

**Input**: Kornel, 2026-11-27: "What I want in a pull request is that the deploy step would deploy at least the agentic
part of the application for which we can run evals. I don't want the agent to start on a runner. I want the agent to
be actually present in AWS, and I want the evaluations to run against a deployed agent [...] And then once that runs
and everything is good there, or not good, depending, I want it to be destroyed. So be mindful to clean up all the
resources for feature branches. [...] It looks very much like it is done in production. We want to be as close as
possible to it." The coordinator added: isolated, prefixed stack per pull request with its own state; no write access
to production data or the production state; deploy and destroy rights scoped to the pull-request prefix; always
destroy (also on failure, cancel or close); sweep orphaned stacks; keep the QA dashboard and the quality ledger fed;
keep per-PR cost low and report it. Builds on the eval gate and red team (specs/014-eval-gate-redteam) and the QA
dashboard (specs/016-qa-dashboard).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every pull request that can change the AI is evaluated against a deployed agent (Priority: P1)

When a ready (non-draft) pull request can change what the AI does, CI deploys the agentic part of QuickRead from that
pull request's code into AWS as a stack of its own: the agent runtime with the digest, podcast and topics agents, the
guardrail in front of them, and the data stores the agents read (topic catalogue, story memory). It is built and
configured the same way production is, from the same infrastructure definition, so a change to the agent's
infrastructure is tested too. The golden-set evals and the prompt-injection red team then call that deployed agent
over its real invocation API, exactly as the production web view and daily run call the production agent. The eval
runner only prepares inputs, reads results and scores them; no agent code runs in the CI runner. The regression gate
(specs/014) decides pass or fail on the scores as before.

**Why this priority**: this is the request. It makes the gate test the system that will ship (packaging, runtime,
permissions, environment, guardrail wiring), not a copy of the code in a CI container.

**Independent Test**: open a pull request that touches `quickread/agents.py`; the check deploys a stack named after the
pull request, the run log shows every agent call going to that stack's runtime, the gate verdict appears in the job
summary, and the stack is gone afterwards.

**Acceptance Scenarios**:

1. **Given** a ready pull request that changes agent code, prompts, evals, the agent's infrastructure or dependencies,
   **When** it is opened or updated, **Then** a stack for that pull request is deployed, the golden set and red team
   run against it, and the gate passes only when no metric regressed against the baseline.
2. **Given** the deployed agent, **When** the evals run, **Then** every digest, podcast and topics-agent call is an
   invocation of that pull request's runtime, and the agent reads articles over HTTPS, screens them with that stack's
   guardrail, and reads and changes that stack's catalogue and story memory, as production does.
3. **Given** a pull request that changes nothing the agents depend on (web UI only, docs), **When** it runs, **Then**
   nothing is deployed, no model is called and the check passes.
4. **Given** a draft pull request, **When** it is pushed, **Then** nothing is deployed until it is marked ready.
5. **Given** the stack fails to deploy, **When** the check runs, **Then** it fails with the deploy error (a broken
   deploy is a failed gate, not a skipped one), and the partial stack is destroyed.

---

### User Story 2 - Nothing a pull request deploys outlives its check (Priority: P1)

Every stack is destroyed when its check ends, whatever the outcome: gate passed, gate failed, evals crashed, deploy
failed half way, the run was cancelled by a newer push, or it timed out. Closing or merging the pull request destroys
any stack that is still there. A scheduled sweeper destroys any pull-request stack older than a time limit that no
check is using, and lists any pull-request-tagged resource that survived so it cannot go unnoticed.

**Why this priority**: the owner asked for it explicitly ("be mindful to clean up all the resources"), and a forgotten
stack costs money and clutters the account.

**Independent Test**: cancel a check while its stack is deploying; the cleanup step destroys what was created and the
account has no resource tagged with that pull request afterwards. Leave a stack behind on purpose; the next sweeper
run destroys it.

**Acceptance Scenarios**:

1. **Given** a check that passed or failed, **When** it ends, **Then** its stack is destroyed in the same run.
2. **Given** a newer push to the same pull request, **When** the older run is still going, **Then** the older run is
   cancelled, its stack is destroyed, and only then does the newer run deploy (two runs never share one stack).
3. **Given** a pull request is closed or merged, **When** a stack for it still exists, **Then** it is destroyed.
4. **Given** a pull-request stack whose state is older than the time limit, **When** the sweeper runs, **Then** it is
   destroyed and its state removed.
5. **Given** a resource tagged as a pull-request resource with no stack state behind it, **When** the sweeper runs,
   **Then** the sweeper run fails and names the resource.

---

### User Story 3 - A pull request cannot touch production (Priority: P1)

The identity CI uses for pull requests can create, change and delete only resources named with the pull-request
prefix and only the pull-request state files. It cannot read or write the production catalogue, story memory,
digests, secrets or state, cannot change production resources, and cannot give the roles it creates more power than
a fixed boundary allows (calling models and the guardrail, logging, and the pull-request stack's own data). Each pull
request has its own state file and its own resource names, so two open pull requests never collide. Because a pull
request can edit its own workflow, these limits live in the identity, not in the workflow.

**Why this priority**: a pull request's code is unreviewed until it merges; deploying it must not be a path into
production data or a privilege escalation.

**Independent Test**: offline plan tests assert the pull-request identity's permissions: every write is limited to the
prefix, roles can only be created with the boundary, and nothing grants access to the production table, memory,
secrets or state.

**Acceptance Scenarios**:

1. **Given** the pull-request identity, **When** it tries to write the production catalogue or state, **Then** AWS
   denies it.
2. **Given** the pull-request identity, **When** it creates a role without the boundary, or edits or removes the
   boundary, **Then** AWS denies it.
3. **Given** two open pull requests, **When** both run at once, **Then** each deploys, evaluates and destroys its own
   stack without touching the other's.

---

### User Story 4 - Results stay visible and the cost of each run is known (Priority: P2)

The gate verdict and every red-team attack are written to the quality ledger as before (suites `golden_pr` and
`redteam`, source `pr`), so the QA dashboard's history shows pull-request runs. The job summary reports the run's
estimated cost: model tokens and guardrail units used by the deployed agent and by the judge, plus how long the stack
existed.

**Why this priority**: the QA dashboard and ledger are the talk's measurement story; cost is the owner's constraint.

**Independent Test**: after a pull-request run, the ledger has `golden_pr` and `redteam` records with source `pr` for
that commit, and the job summary shows a cost line.

**Acceptance Scenarios**:

1. **Given** a finished run, **When** the ledger is queried for that commit, **Then** it has the gate's metrics and one
   record per attack.
2. **Given** a finished run, **When** the job summary is read, **Then** it shows the estimated USD for the agent's and
   the judge's model and guardrail use, and the stack's lifetime.

### Edge Cases

- Deploy succeeds but the runtime is not ready yet: the eval runner retries the first call for a short while before
  failing.
- A run is cancelled during deploy or destroy: the cleanup step runs after the cancel and waits for the state lock; a
  stack it cannot destroy is left for the sweeper (and the run says so).
- A stale state lock left by a killed run: the sweeper clears locks older than the time limit before destroying.
- The pull request edits the eval code: the evals run from the pull request's code (as in specs/014), but only
  against that pull request's stack, with the pull-request identity's limits.
- A pull request from a fork: GitHub gives it no AWS identity; the check skips as in specs/014.
- The agent writes logs to log groups the runtime creates itself: they are removed with the stack.
- The evals need articles the agent can fetch: the golden texts are served from inside the pull-request stack, so the
  agent fetches them over HTTPS like real articles; nothing in the agent code knows it is being evaluated.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: For every ready pull request whose changes can affect the agents (agent code, evals, the runtime's
  infrastructure, dependencies, workflows), CI MUST deploy a stack of the agentic part from that pull request's code,
  run the golden set and red team against it, run the regression gate, and destroy the stack in the same run.
- **FR-002**: The pull-request stack MUST be defined by the same infrastructure code as production's agent runtime,
  guardrail and agent role, so the two cannot drift; only names, sizes of data and production-only settings
  (deletion protection, backups, schedules, email, web view) differ.
- **FR-003**: The evals MUST call the deployed runtime for every digest, podcast and topics-agent run. The CI runner
  MUST NOT run agent code. It may seed and read the stack's catalogue and story memory, call the judge model, compute
  embeddings for seeding and dedup, and call the stack's guardrail directly for the guardrail scores.
- **FR-004**: Every resource of a pull-request stack MUST carry the pull-request prefix in its name and tags that
  identify it as a pull-request resource and name its pull request.
- **FR-005**: Each pull request MUST have its own state file, apart from the production, CI and QA dashboard states.
- **FR-006**: The stack MUST be destroyed at the end of every run (pass, fail, crash, cancel, timeout), and when the
  pull request is closed. Two runs of one pull request MUST NOT overlap.
- **FR-007**: A scheduled sweeper MUST destroy pull-request stacks older than a time limit, clear stale locks, and fail
  loudly naming any pull-request-tagged resource left without a stack.
- **FR-008**: The pull-request identity MUST be limited to pull-request-prefixed resources and pull-request state;
  roles it creates MUST carry a fixed permissions boundary it cannot change; it MUST NOT be able to read or write
  production data, secrets or state.
- **FR-009**: Results MUST be written to the quality ledger as in specs/014 (`golden_pr`, `redteam`, source `pr`) and
  uploaded as a run artifact.
- **FR-010**: The job summary MUST report an estimated cost for the run (agent and judge model tokens, guardrail units)
  and the stack's lifetime.
- **FR-011**: The production agent's answers MUST stay compatible with its callers (the daily run and web view); any
  field added for the evals is additive.
- **FR-012**: The local `make eval-live` (in-process agents) MUST keep working for development and for the QA
  dashboard's runs (specs/016).

### Key Entities

- **Pull-request stack**: the agent runtime, guardrail, agent role, catalogue table, story memory, code bucket and a
  test-article server for one pull request; named and tagged with its number; lives at most one check run.
- **Pull-request state**: one state file per pull request, deleted when the stack is destroyed.
- **Permissions boundary**: the fixed ceiling on what any role in a pull-request stack can do.
- **Eval report, gate report, ledger records**: unchanged from specs/014, plus agent usage in the report.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of the agent calls in a pull-request eval run go to that pull request's deployed runtime.
- **SC-002**: After any pull-request run ends, the account holds no resource tagged with that pull request within
  15 minutes (or after the next sweeper run, at most 2 hours, if the run was killed).
- **SC-003**: A pull-request run (deploy, evals, destroy) finishes in under 40 minutes.
- **SC-004**: A pull-request run costs under USD 1 in AWS usage, reported in its summary.
- **SC-005**: The pull-request identity is denied every write to production resources and state (asserted by tests and
  shown once live).
- **SC-006**: Pull-request results appear in the QA dashboard's history (ledger source `pr`) for every run that
  produced scores.

## Assumptions

- "The agentic part" is the agent runtime with its guardrail, role and the stores the agents read; the daily Lambda,
  web view, email, schedules, canary, judge Lambda, dashboards and alarms stay production-only (they send email or need
  the domain). Kornel said "at least the agentic part".
- The eval-gate job of specs/014 is replaced: the pull-request run is now deploy, evaluate, gate, destroy. The job
  keeps the name `eval-gate`, so the `CLAUDE.md` merge rule still applies.
- The baseline from specs/014 stays valid: the deployed agent runs the same code on the same model with the same
  guardrail configuration. If the first deployed run shows a systematic shift, the baseline is refreshed in a reviewed
  commit with the reason.
- The judge (Nova Pro) and the embedding calls for seeding stay in the runner: they are the measuring instrument, not
  the system under test.
- The post-deploy `eval-live` job on main and the QA dashboard's runs keep running the agents in-process: pointing them
  at the production runtime would let the topic chats change the owner's real catalogue.
- Time limit for the sweeper: 2 hours (a run takes under 40 minutes); the sweeper runs hourly.
- Only the owner and Claude push branches to this private repository; the identity limits still assume a pull request
  can be hostile.
