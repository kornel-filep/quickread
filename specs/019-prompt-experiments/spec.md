# Feature Specification: Prompt experiments on the QA dashboard

**Feature Branch**: `claude/project-thread-im508x` | **Created**: 2026-11-30 | **Status**: Draft

**Input**: Kornel (via the project chat), for a ~45-minute talk on Quality Engineering on AWS that builds on the QA
dashboard at quickread-qa.kfilep.me (specs/016-qa-dashboard, specs/018-compare-runs): (1) record each agent's prompts
with every run and show them on the run page; (2) highlight prompt differences when comparing runs, with a prompt diff;
(3) let Kornel edit the agents' prompts when scheduling a run, as per-run overrides that never change production
prompts; (4) then generate at least ten real runs (Nova 2 Lite up to Claude Sonnet, prompt variants expected to improve
and to worsen scores, a self-judged run), all visible and comparable, and report what they cost.

**Today**: a run records its model, judge, guardrail, evals and commit, but not the prompts the agents ran with. Two
runs of the same commit and model can only differ by chance. The only way to try a different prompt is a code change,
a merge and a deploy, which also changes production. Run cost is estimated for Bedrock models only: a run on a Claude
model reports the judge's cost and leaves out the agents' Claude tokens.

**Why now**: the talk's experiment is "change one thing, measure the effect". Prompts are the cheapest thing to change
and the one the audience most wants to see; the comparison page (specs/018) already shows the effect, but not the cause.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See the prompts a run used (Priority: P1)

Kornel opens a finished run and sees, for each QuickRead agent (digest, podcast, topics chat), the system prompt it ran
with, and whether that prompt was the production prompt of the tested commit or an override for this run.

**Why this priority**: without the recorded prompts, no prompt comparison or override can be trusted; it is the base
of the other stories.

**Independent Test**: start any run with live evals; when it finishes, its page lists the three agents' prompts, each
marked "production".

**Acceptance Scenarios**:

1. **Given** a finished run with live evals, **When** Kornel opens it, **Then** each agent's prompt can be read in
   full on the page, marked "production" or "edited for this run".
2. **Given** a run made before this feature (no prompts recorded) or a run with offline evals only, **When** Kornel
   opens it, **Then** the page says no prompts were recorded instead of showing empty prompts.

---

### User Story 2 - Start a run with edited prompts (Priority: P1)

In the run form Kornel opens an agent's prompt, which is pre-filled with the production prompt of the deployed commit,
edits it, optionally gives the run a short label (for example "digest: no read limit"), and starts the run. The agents
in that run use the edited prompt; production keeps its own.

**Why this priority**: it is the experiment itself, and the request's central ask.

**Independent Test**: start a ranking run with a deliberately weakened digest prompt and the label "weak digest"; the
run list shows the label and that the digest prompt was edited, the run page shows the edited prompt, and the next
daily digest still runs with the production prompt.

**Acceptance Scenarios**:

1. **Given** the run form, **When** Kornel edits the digest prompt and starts the run, **Then** the run uses the edited
   digest prompt and the production podcast and topics prompts, and its page and list entry say the digest prompt was
   edited.
2. **Given** an edited prompt, **When** Kornel presses "Reset", **Then** the prompt returns to the production text and
   is no longer sent as an override.
3. **Given** a prompt edited back to exactly the production text, **When** the run starts, **Then** it counts as not
   edited.
4. **Given** an empty prompt, a prompt longer than the allowed length, an unknown agent name or a label longer than the
   allowed length (for example a hand-made request), **When** it is sent, **Then** the run is refused with the reason
   and does not start.
5. **Given** edited prompts and offline evals only, **When** Kornel starts the run, **Then** it is refused: offline evals
   call no agent, so the edit would have no effect.
6. **Given** any run with edited prompts, **When** it runs or after it finishes, **Then** the prompts QuickRead uses for
   the daily digest, podcast and topic chat are unchanged.

---

### User Story 3 - See which prompts differ between compared runs (Priority: P1)

On the comparison page, the set-up table marks the runs' prompts as differing when any agent's prompt differs, and a
"Prompt changes" section shows, for each agent whose prompt differs, the lines each run removed and added compared with
the baseline run A.

**Why this priority**: a score change is only explained when the audience sees what changed in the prompt.

**Independent Test**: compare a production-prompt run (A) with a run whose digest prompt was weakened (B); the set-up
table marks prompts as differing, and the prompt changes show B's removed and added digest lines and nothing for the
podcast and topics prompts.

**Acceptance Scenarios**:

1. **Given** runs whose prompts differ only for the digest agent, **When** the comparison loads, **Then** only the digest
   agent has a prompt diff, and the set-up table shows which agents' prompts differ.
2. **Given** runs with identical prompts, **When** the comparison loads, **Then** no prompt diff is shown and the set-up
   table does not mark prompts as differing.
3. **Given** a compared run with no recorded prompts, **When** the comparison loads, **Then** it says that run's prompts
   are unknown and compares the others.
4. **Given** a diff, **When** it is read on a projector, **Then** removed and added lines are told apart by a sign
   (− / +) and not by colour alone.

---

### User Story 4 - Know what a run cost, Claude included (Priority: P2)

A run's estimated cost counts every model call it made, on Bedrock and on the Anthropic API, so runs on different
models and prompts can be compared on cost as well as quality.

**Why this priority**: the Anthropic API credit is small (about 100 USD a month); experiments on Claude must be costed,
and the talk compares quality per dollar.

**Independent Test**: a run with a Claude model under test reports non-zero Claude tokens and a cost that includes
them.

**Acceptance Scenarios**:

1. **Given** a run whose model under test is a Claude model, **When** it finishes, **Then** its token counts include the
   Claude model and its estimated cost includes those tokens at list price.
2. **Given** a run whose judge is a Claude model, **When** it finishes, **Then** the judge's Claude tokens are counted.

### Edge Cases

- The deployed commit changes between opening the form and starting the run: the pre-filled prompts are the ones the
  form loaded; the run records the prompts it actually used.
- An edited prompt that makes an agent fail (for example one that never submits a digest): the run still finishes,
  with the failures in its scores, and its page shows the prompt that caused them.
- A prompt with characters such as quotes, braces, non-ASCII or long lines: stored and used exactly as written.
- Prompts are long (a few thousand characters each): the run page shows them collapsed by default and in full on demand.
- Compared runs with different commits: their production prompts may differ too; the diff shows it the same way.
- A run started outside the dashboard (for example the CI eval after a deploy): it records its prompts too.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every live eval run MUST record the system prompt of each QuickRead agent it ran with (digest, podcast,
  topics), and which of them were edited for the run, in its results.
- **FR-002**: The run page MUST show each recorded prompt in full (collapsed by default), marked production or edited,
  and say so when no prompts were recorded.
- **FR-003**: The run form MUST let the owner edit each agent's prompt, pre-filled with the production prompt of the
  deployed commit, reset it to production, and give the run an optional label.
- **FR-004**: An edited prompt MUST apply only to the agents inside that eval run. Production prompts, the deployed
  agents and the daily digest MUST NOT change.
- **FR-005**: The app MUST refuse a run whose prompt overrides name an unknown agent, are empty or longer than 20,000
  characters, or come without any live eval, and a label that is not text of at most 80 characters.
- **FR-006**: The run list and the run page MUST show a run's label and which agents' prompts were edited.
- **FR-007**: The comparison MUST mark prompts as a differing set-up attribute when any agent's prompt differs, name the
  agents whose prompts differ, and show a line diff of each differing prompt against run A, with removed and added
  lines marked by sign and colour.
- **FR-008**: A run's token counts and estimated cost MUST include Claude model calls (model under test and judge) at
  list prices, alongside the Bedrock calls.
- **FR-009**: The quality ledger records of a run MUST let runs with different prompts be told apart (a prompt
  fingerprint per run).
- **FR-010**: Recorded prompts and labels are not secrets, but the app MUST keep its existing rule of never putting the
  password, cookies or keys in logs, traces or run settings.

### Key Entities

- **Agent prompt**: the system prompt of one QuickRead agent (digest, podcast, topics) as a run used it; production (as
  in the tested commit) or edited for the run.
- **Prompt override**: an agent name and the text to use instead of the production prompt, for one run only.
- **Run** (specs/016 data-model.md): gains a label, the names of the agents whose prompts were edited, and, in its
  results, the prompts it used.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of live eval runs started after the release show the prompts they used on their run page.
- **SC-002**: Starting a run with one edited prompt takes under one minute of the owner's time and no code change,
  merge or deploy.
- **SC-003**: 0 production prompts change as a result of any run (verified by tests and by the daily digest after the
  experiment runs).
- **SC-004**: On a comparison of two runs that differ in one agent's prompt, a viewer can name the changed agent and
  the changed lines in under ten seconds, from a projector.
- **SC-005**: At least ten real runs started through the dashboard's own run API (models from Nova 2 Lite to Claude
  Sonnet; prompt variants expected to raise and to lower scores; one self-judged run) are visible and comparable, and
  their total estimated cost is reported.

## Assumptions

- "The agents' prompts" are the three QuickRead agents' system prompts (digest, podcast, topics chat). The judge prompt,
  the guardrail and the judge-agreement prompt are measurement, not the system under test; they are not editable here
  and not recorded per run (they change only with a commit, which the run already records).
- Overrides apply to runs where the agents run inside the eval runner (every dashboard run). The pull-request eval
  against a deployed agent stack (specs/017) tests deployed code and does not accept overrides.
- One label per run, set at start; runs cannot be renamed afterwards.
- The prompt diff is line-based (prompts are written as one rule per line); word-level highlighting is not built.
- Cost stays an estimate from token counts and list prices, as today; the Anthropic console remains the record of
  actual spend.
- Generating the ten runs (SC-005) is done through the deployed dashboard's API like the owner would (signed in, one
  run at a time), never by writing reports or ledger records directly.
