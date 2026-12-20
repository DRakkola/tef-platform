#!/bin/bash
# Run from a clean checkout of main. CI dependencies are pinned to ci.yml.
set -euo pipefail
export CI=true
test -d apps/api && test -d apps/web
docker run --rm --network none -w /repo -v "$PWD:/repo:ro" \
  ghcr.io/gitleaks/gitleaks:v8.28.0 git /repo --redact --no-banner --log-opts=--all
(
  cd apps/api
  uv sync --frozen --all-groups --python 3.14
  uv run --frozen ruff check .
  uv run --frozen ruff format --check .
  uv run --frozen mypy app
  uv run --frozen bandit -r app
  uv run --frozen pip-audit
  uv run --frozen pytest -v
) &
backend=$!
(
  cd apps/web
  corepack pnpm@10.4.0 install --ignore-workspace --frozen-lockfile
  corepack pnpm@10.4.0 lint
  corepack pnpm@10.4.0 exec tsc -b
  corepack pnpm@10.4.0 test
  corepack pnpm@10.4.0 build
) &
frontend=$!
status=0
wait "$backend" || status=1
wait "$frontend" || status=1
exit "$status"
