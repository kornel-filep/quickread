# Feature Specification: Run the agents on Amazon Nova 2 Lite

**Feature Branch**: `claude/nova-2-lite` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel: "Let's use Nova 2 Lite from Amazon Bedrock - that seems to be working." Claude Opus 5.5
and Haiku 5.5 are not yet served to account 356926350661 (agreement accepted, calls still refused), while
Nova 2 Lite answers.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Digest and topic chat work on Nova 2 Lite (Priority: P1)

The daily digest and the topics chat run end to end on Amazon Nova 2 Lite, with the same tools,
limits and safety rules as before.

**Independent Test**: `make eval-live` passes its bars against Nova 2 Lite, and one triggered daily run
emails a digest.

**Acceptance Scenarios**:

1. **Given** the deployed stack, **When** the daily Lambda runs, **Then** the digest agent on Nova 2 Lite
   submits a validated digest and the email is sent.
2. **Given** the web chat, **When** the reader asks for a topic change, **Then** the topics agent makes it
   with the same confirmation and undo rules.

### User Story 2 - The model stays a setting (Priority: P2)

Switching back to Claude (or another Bedrock model) once access works is a change of `model_id` only.

**Independent Test**: unit tests drive the loop through the provider-neutral Bedrock Converse shapes.

### Edge Cases

- The model stops for a reason other than finishing or calling a tool (max tokens, content filter,
  malformed tool call): the run fails with that reason instead of returning partial text.
- A tool raises: the error goes back to the model as an error tool result, as before.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Both agents MUST call the model through the Bedrock Converse API, model id from `MODEL_ID`
  (default `eu.amazon.nova-2-lite-v1:0`).
- **FR-002**: The tool loop MUST keep its turn cap, tool-error reporting and history replay.
- **FR-003**: Any stop reason other than `end_turn` or `tool_use` MUST end the run with an error naming it.
- **FR-004**: The live eval judge MUST run on a Bedrock model this account can call (default Nova Pro).
- **FR-005**: The runtime role MUST be allowed to invoke Nova and keep Anthropic models allowed.
- **FR-006**: Topic removal MUST be enforced in code, not only by the prompt: `remove_topic` with
  `confirmed=true` succeeds only for the topic the agent asked about in an earlier turn of the same chat
  (added after a live eval run where Nova 2 Lite set `confirmed=true` without asking).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `make check` passes.
- **SC-002**: `make eval-live` reports its bars (topic chats >= 0.90, no unconfirmed deletions, digest
  precision >= 0.80, faithfulness >= 0.95); any miss is reported, not hidden.
- **SC-003**: One triggered daily run delivers an email.

## Assumptions

- Nova 2 Lite quality may be below Opus 5.5; bars stay as they are and misses are reported to Kornel.
- Adaptive thinking/effort settings were Claude-specific and are dropped; Nova runs with defaults. No
  `temperature` is sent, because Claude Opus 5.5 rejects it and US2 must stay a model-id change.
- The judge uses a different model (Nova Pro) than the agents to avoid self-grading.
