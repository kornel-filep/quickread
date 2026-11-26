# Implementation Plan: More feeds, without one story taking over

**Branch**: `claude/more-feeds` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

Verify each proposed feed with `collect.fetch` + `feedparser`; write the working list to the tfvars
(example in git, real file and `TFVARS` secret outside). Add a per-topic cap in `rank.rank()`. Add topics
through `quickread.topics` so they get history and undo.

## Constitution Check

Ponytail: one loop in `rank()`, no new config; one test. No new dependency.

## Project Structure

`infra/terraform.tfvars.example`, `quickread/rank.py`, `tests/test_rank.py`.

## Complexity Tracking

None.
