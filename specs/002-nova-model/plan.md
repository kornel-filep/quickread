# Implementation Plan: Run the agents on Amazon Nova 2 Lite

**Branch**: `claude/nova-2-lite` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

Replace the Anthropic Messages client in `quickread/agents.py` with boto3 `bedrock-runtime` Converse,
which serves Nova and Claude alike. Same loop, Converse message shapes. Drop the `anthropic`
dependency and the Mantle IAM grant; allow `amazon.nova-*` foundation models.

## Technical Context

**Language**: Python 3.13 · **Dependencies**: boto3 (already present); `anthropic[bedrock]` removed ·
**Testing**: pytest with the fake client switched to Converse shapes; live evals · **Infra**: OpenTofu.

## Constitution Check

- Spec-driven: this spec/plan/tasks. Ponytail: no adapter layer; the loop speaks Converse directly.
- Tests: the existing loop tests are kept and moved to the new shapes; one test for FR-003.
- Deletes a dependency and an IAM shortcut (`bedrock-mantle:CreateInference`, T031 of 001).

## Project Structure

- `quickread/agents.py`: `client()`, `run()`, user-message shape in both agents.
- `tests/conftest.py`, `tests/test_agents.py`: fake client and assertions.
- `evals/live.py`: Converse client with pre-resolved credentials; judge via a forced tool call.
- `infra/main.tf`, `infra/variables.tf`, `infra/terraform.tfvars.example`: model default and IAM.
- `pyproject.toml`, `uv.lock`: drop `anthropic`.

## Complexity Tracking

None.
