#!/bin/sh
# Runs spike/agentcore_spike.py with the caller's AWS CLI login, then copies the small outputs to spike/out/.
# Temporary: removed before the PR. Usage: sh spike/run.sh [--parts LIST] [--keep]
set -eu
cd "$(dirname "$0")/.."
uv sync --locked --quiet
eval "$(aws configure export-credentials --format env)"
export AWS_REGION="${AWS_REGION:-eu-central-1}"
mkdir -p build/agentcore-spike spike/out
uv run python spike/agentcore_spike.py --out build/agentcore-spike "$@" 2>&1 | tee build/agentcore-spike/run.log
cp build/agentcore-spike/report.json build/agentcore-spike/run.log spike/out/
cp build/agentcore-spike/docs_*.json spike/out/ 2>/dev/null || true
echo "outputs in spike/out (prod_session_docs.json stays in build/agentcore-spike)"
