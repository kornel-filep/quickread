#!/bin/sh
# One command for every offline check: unit tests, offline evals, OpenTofu fmt/validate/test.
set -eu
cd "$(dirname "$0")/.."
uv sync --locked --quiet
echo "== unit tests"
uv run pytest -q
echo "== offline evals"
uv run python evals/offline.py
echo "== infrastructure"
if ! command -v tofu >/dev/null 2>&1; then
  echo "SKIPPED: tofu not installed (https://opentofu.org/docs/intro/install/)"
  exit 0
fi
tofu -chdir=infra fmt -check -recursive
if tofu -chdir=infra init -backend=false -input=false >/dev/null 2>&1; then
  tofu -chdir=infra validate -no-color
  tofu -chdir=infra test -no-color
else
  echo "SKIPPED: tofu init could not download providers"
fi
