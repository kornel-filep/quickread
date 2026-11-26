# Feature Specification: More feeds for Kornel's interests, without one story taking over

**Feature Branch**: `claude/more-feeds` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel listed his interests (tech: Nvidia, GPUs, AI, programming languages; electric cars;
video games incl. GTA and viral games; Formula 1; fun history; books like Stormlight Archive, Red Rising,
The Will of the Many) and approved adding all the proposed feeds.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The digest draws from feeds for every interest (Priority: P1)

**Independent Test**: every configured feed parses with the app's own fetcher; a local collect + rank
on live feeds yields candidates from several interests.

### User Story 2 - One big story cannot crowd out the rest (Priority: P1)

On 2026-11-26 the GTA 6 launch filled 19 of 40 candidate slots and no AI, history or book item made it.

**Independent Test**: `tests/test_rank.py::test_one_topic_cannot_take_every_slot`.

### Edge Cases

- Feeds that fail (404, 429, over the 2 MB cap) are swapped for a working equivalent or dropped.
- Reddit feeds rate-limit (429) or 404 for non-browser clients even from a home IP; dropped.

## Requirements *(mandatory)*

- **FR-001**: `infra/terraform.tfvars.example` lists the verified feeds, grouped by interest.
- **FR-002**: `rank()` lets a topic fill at most a quarter of the candidate slots while other topics
  have candidates; leftover slots are filled by score.
- **FR-003**: matching interest topics exist in the live catalogue (data, not code).

## Success Criteria *(mandatory)*

- **SC-001**: `make check` passes; all configured feeds parse.

## Assumptions

- The live feed list is in the `TFVARS` secret / local `terraform.tfvars`; the example mirrors it.
- Cap of a quarter: 10 of 40 slots, enough for a big story, leaves room for three other topics.
