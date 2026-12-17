.PHONY: check lint eval-live feedback-drafts build

check:  ## unit tests + offline evals + tofu checks, no AWS needed
	./scripts/check.sh

lint:  ## only the linters (ruff, mypy, oxlint, shellcheck, tflint, checkov)
	./scripts/check.sh lint

eval-live:  ## the golden set against Bedrock; needs AWS credentials. ARGS="--publish --report build/eval-report.json"
	uv sync --locked --quiet && uv run python evals/live.py $(ARGS)

feedback-drafts:  ## consented groups of ratings as draft golden ranking cases in build/feedback-drafts.jsonl; needs AWS credentials
	uv sync --locked --quiet && uv run python evals/feedback.py

build:  ## build/quickread.zip for Lambda and AgentCore
	./scripts/build.sh
