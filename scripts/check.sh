#!/bin/sh
# One command for every offline check: linters, unit tests, offline evals, web UI tests + build, OpenTofu.
# `check.sh lint` runs only the linters. A linter that is not installed locally prints SKIPPED; CI installs all.
set -eu
cd "$(dirname "$0")/.."
uv sync --locked --quiet
command -v npm >/dev/null 2>&1 || { echo "npm not found: install Node 22+ (https://nodejs.org/)"; exit 1; }
(cd web && npm ci --silent)

echo "== lint"
uv run ruff check .
uv run ruff format --check .
uv run mypy
(cd web && npm run lint --silent)
if command -v shellcheck >/dev/null 2>&1; then shellcheck scripts/*.sh; else echo "SKIPPED shellcheck: not installed"; fi
if command -v tflint >/dev/null 2>&1; then
  (cd infra && tflint --init >/dev/null && tflint --recursive --format compact)
else
  echo "SKIPPED tflint: not installed (https://github.com/terraform-linters/tflint)"
fi
uvx --quiet checkov@3.4.11 --config-file .checkov.yaml # infrastructure security scan; skips and reasons in .checkov.yaml
[ "${1:-}" = lint ] && exit 0

echo "== unit tests"
uv run pytest -q
echo "== offline evals"
uv run python evals/offline.py
echo "== web UI"
(cd web && npm test --silent && npm run build --silent)
echo "== infrastructure"
if ! command -v tofu >/dev/null 2>&1; then
  echo "SKIPPED: tofu not installed (https://opentofu.org/docs/intro/install/)"
  exit 0
fi
tofu -chdir=infra fmt -check -recursive
for dir in infra infra/ci infra/qa infra/modules/agents infra/pr; do # infra/ci: GitHub roles (specs/005, 014, 017); infra/qa: specs/016-qa-dashboard; infra/pr: PR stacks (specs/017)
  if tofu -chdir=$dir init -backend=false -input=false >/dev/null 2>&1; then
    tofu -chdir=$dir validate -no-color
    tofu -chdir=$dir test -no-color
  else
    echo "SKIPPED: tofu init could not download providers for $dir"
  fi
done
