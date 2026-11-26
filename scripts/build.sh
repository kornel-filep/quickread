#!/bin/sh
# Builds build/quickread.zip: app code + arm64 Linux wheels for Python 3.13 + the built web UI.
# The same zip runs both Lambdas (arm64) and the AgentCore Runtime (arm64 only).
set -eu
cd "$(dirname "$0")/.."
rm -rf build && mkdir -p build/pkg
uv export --locked --no-dev --no-emit-project --no-hashes --quiet -o build/requirements.txt
uv pip install --quiet --target build/pkg --python-platform aarch64-manylinux2014 --python-version 3.13 \
  --only-binary=:all: -r build/requirements.txt
cp -r quickread main.py build/pkg/
# the web UI (specs/004-web-ui-shadcn), served by quickread/web.py from quickread/static
(cd web && npm ci --silent && npm run build --silent)
cp -r web/dist build/pkg/quickread/static
find build/pkg -name '__pycache__' -prune -exec rm -rf {} +
# AgentCore needs 644 files and 755 directories
find build/pkg -type d -exec chmod 755 {} + && find build/pkg -type f -exec chmod 644 {} +
(cd build/pkg && zip -qrX ../quickread.zip .)
ls -lh build/quickread.zip
