#!/bin/sh
# Builds deployment packages from the same app code and arm64 Linux wheels for Python 3.13:
#   build/quickread.zip  Reader jobs and API (+ the built web UI). No OpenTelemetry: the ADOT Lambda layer brings it, and a
#                        second copy in the function would shadow the layer's (specs/006-observability-evals).
#   build/agent.zip      the AgentCore Runtime (arm64 only): the same plus aws-opentelemetry-distro, which its entry
#                        point `opentelemetry-instrument main.py` needs.
#   build/canary.zip     the Synthetics canary: quickread/canary.py alone, as python/canary.py (specs/007-live-quality-evals).
#   build/qa.zip         the QA dashboard's Lambda (specs/016-qa-dashboard): the web Lambda's packages + qa/, with the
#                        QA UI (web/dist-qa) where quickread/web.py serves static files from.
#   build/qa-src.zip     git archive of HEAD: the source a QA dashboard run tests.
set -eu
cd "$(dirname "$0")/.."
rm -rf build && mkdir -p build/pkg
(cd web && npm ci --silent && npm run build --silent) # the web UI (specs/004-web-ui-shadcn)

pack() { # pack <dir> <zip> <uv export args...>: install the locked wheels, add the app, zip with AgentCore's modes
  dir=$1 zip=$2 && shift 2
  uv export --locked --no-dev --no-emit-project --no-hashes --quiet "$@" -o "build/$zip.txt"
  uv pip install --quiet --target "$dir" --python-platform aarch64-manylinux2014 --python-version 3.13 \
    --only-binary=:all: -r "build/$zip.txt"
  cp -R quickread main.py "$dir/"
  rm "$dir/quickread/migrate.py" # operator-only command, never run in a deployed function
  cp -R web/dist "$dir/quickread/static" # served by quickread/web.py
  find "$dir" -name '__pycache__' -prune -exec rm -rf {} +
  # AgentCore needs 644 files and 755 directories; console scripts (opentelemetry-instrument) stay executable
  find "$dir" -type d -exec chmod 755 {} + && find "$dir" -type f -exec chmod 644 {} +
  for f in "$dir"/bin/*; do # point console scripts at the runtime's python, not this machine's (portable, no sed -i)
    [ -f "$f" ] || continue
    { echo '#!/usr/bin/env python3'; tail -n +2 "$f"; } >"$f.new" && mv "$f.new" "$f" && chmod 755 "$f"
  done
  (cd "$dir" && zip -qrX "../$zip" .)
}
pack build/pkg quickread.zip
pack build/agent agent.zip --group agent
mkdir -p build/canary/python && cp quickread/canary.py build/canary/python/ && (cd build/canary && zip -qrX ../canary.zip python)
cp -R build/pkg build/qa && rm -rf build/qa/quickread/static && cp -R web/dist-qa build/qa/quickread/static && cp -R qa build/qa/
find build/qa -name '__pycache__' -prune -exec rm -rf {} + && (cd build/qa && zip -qrX ../qa.zip .)
git archive --format=zip -o build/qa-src.zip HEAD
ls -lh build/*.zip
