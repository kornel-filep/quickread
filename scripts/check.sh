#!/bin/sh
# One command for every offline check: unit tests, offline evals, web UI tests + build, OpenTofu fmt/validate/test.
set -eu
cd "$(dirname "$0")/.."
uv sync --locked --quiet
echo "== unit tests"
uv run pytest -q
echo "== offline evals"
uv run python evals/offline.py
echo "== web UI"
command -v npm >/dev/null 2>&1 || { echo "npm not found: install Node 22+ (https://nodejs.org/)"; exit 1; }
(cd web && npm ci --silent && npm test --silent && npm run build --silent)
echo "== infrastructure"
if ! command -v tofu >/dev/null 2>&1; then
  echo "SKIPPED: tofu not installed (https://opentofu.org/docs/intro/install/)"
  exit 0
fi
tofu -chdir=infra fmt -check -recursive
for dir in infra infra/ci; do # infra/ci: the GitHub deploy role (specs/005-deploy-on-merge)
  if tofu -chdir=$dir init -backend=false -input=false >/dev/null 2>&1; then
    tofu -chdir=$dir validate -no-color
    tofu -chdir=$dir test -no-color
  else
    echo "SKIPPED: tofu init could not download providers for $dir"
  fi
done
