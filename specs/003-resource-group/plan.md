# Implementation Plan: One place to see every QuickRead resource

**Branch**: `claude/resource-group` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

One `aws_resourcegroups_group` with a `TAG_FILTERS_1_0` query on `Project = quickread`, an output with
its console link, a bootstrap line tagging the state bucket, and a README section.

## Constitution Check

Spec-driven (this spec). Ponytail: reuses the existing `default_tags`; no new tagging code.
Stacked on the Nova branch because that is what is deployed.

## Project Structure

`infra/main.tf`, `infra/outputs.tf`, `infra/README.md`. No new test: a static tag query has no logic to test.

## Complexity Tracking

None.
