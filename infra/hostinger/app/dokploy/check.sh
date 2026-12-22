#!/usr/bin/env bash
# The checkout is read-only. Neither test container receives release credentials.
set -euo pipefail
checkout=$(realpath "${1:?checkout required}")
docker run --rm --network none -w /repo -v "$checkout:/repo:ro" \
  ghcr.io/gitleaks/gitleaks:v8.28.0 git /repo --redact --no-banner --log-opts=--all

docker build -q -t tef-release-checks:py314 - <<'DOCKERFILE'
FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.8.11 /uv /usr/local/bin/uv
DOCKERFILE

run_check() {
  docker run --rm --cap-drop ALL --security-opt no-new-privileges --pids-limit 512 \
    -e CI=true -v "$checkout:/source:ro" "$1" sh -ec "$2"
}
run_check tef-release-checks:py314 '
  mkdir /work && cp -R /source/. /work && cd /work/apps/api
  uv sync --frozen --all-groups
  uv run --frozen ruff check .
  uv run --frozen ruff format --check .
  uv run --frozen mypy app
  uv run --frozen bandit -r app
  uv run --frozen pip-audit
  uv run --frozen pytest -q
' &
backend=$!
run_check node:24-alpine '
  mkdir /work && cp -R /source/. /work && cd /work/apps/web
  corepack pnpm@10.4.0 install --ignore-workspace --frozen-lockfile
  corepack pnpm@10.4.0 lint
  corepack pnpm@10.4.0 exec tsc -b
  corepack pnpm@10.4.0 test
  corepack pnpm@10.4.0 build
' &
frontend=$!
status=0
wait "$backend" || status=1
wait "$frontend" || status=1
exit "$status"
