# Feature Specification: One place to see every QuickRead resource

**Feature Branch**: `claude/resource-group` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel: "Add the resource group and tell me how can I list out every resource related to it in
aws web console."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - List QuickRead's resources in the console (Priority: P1)

Kornel opens one Resource Group in the AWS console (eu-central-1) and sees QuickRead's resources.

**Independent Test**: after `tofu apply`, `aws resource-groups list-group-resources --group quickread`
lists the Lambdas, table, bucket, secret and the other tagged resources.

### Edge Cases

- Resource types Resource Groups cannot list (IAM roles are global, EventBridge schedules have no tags)
  are found with Tag Editor or their own console page; documented in `infra/README.md`.
- The hand-made state bucket is tagged by hand in the bootstrap so it shows up too.

## Requirements *(mandatory)*

- **FR-001**: OpenTofu MUST create a tag-based resource group `quickread` matching `Project = quickread`
  (the tag every resource already gets from the provider's `default_tags`).
- **FR-002**: The bootstrap MUST tag the state bucket `Project = quickread`.
- **FR-003**: `infra/README.md` MUST say how to list the resources in the console.

## Success Criteria *(mandatory)*

- **SC-001**: `make check` passes; the group lists the tagged QuickRead resources after apply.

## Assumptions

- Tag-based group over a CloudFormation-stack group: there is no stack, and the tag is already everywhere.
