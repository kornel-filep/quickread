.PHONY: check eval-live build

check:  ## unit tests + offline evals + tofu checks, no AWS needed
	./scripts/check.sh

eval-live:  ## both agents against Bedrock; needs AWS credentials
	uv sync --locked --quiet && uv run python evals/live.py

build:  ## build/quickread.zip for Lambda and AgentCore
	./scripts/build.sh
