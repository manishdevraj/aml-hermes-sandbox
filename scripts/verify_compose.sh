#!/usr/bin/env bash
# Lightweight static hardening check + `docker compose config` validation.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${REPO_ROOT}/docker-compose.yml"
GITIGNORE_FILE="${REPO_ROOT}/.gitignore"
ENV_EXAMPLE="${REPO_ROOT}/.env.example"

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

echo "==> Running static hardening checks on ${COMPOSE_FILE}..."

# 1. No :latest image tag
if grep -E '^\s*image:\s*.*:latest\b' "${COMPOSE_FILE}" >/dev/null; then
  fail "docker-compose.yml must not use :latest tag."
fi

# 2. No /var/run/docker.sock mount (ignore comments)
if grep -vE '^\s*#' "${COMPOSE_FILE}" | grep -F '/var/run/docker.sock' >/dev/null; then
  fail "docker-compose.yml must not mount /var/run/docker.sock."
fi

# 3. Preserve default s6-overlay /init entrypoint (no entrypoint override)
if grep -E '^\s*entrypoint:' "${COMPOSE_FILE}" >/dev/null; then
  fail "docker-compose.yml must not override the default s6-overlay /init entrypoint."
fi

# 4. Dashboard bound strictly to loopback
if grep -vE '^\s*#' "${COMPOSE_FILE}" | grep -F '0.0.0.0:9119' >/dev/null; then
  fail "Dashboard port 9119 must not be exposed on 0.0.0.0."
fi
grep -F '"127.0.0.1:9119:9119"' "${COMPOSE_FILE}" >/dev/null || fail "Missing loopback 127.0.0.1:9119:9119 binding."

# 5. Required mount separation & hardening keys
for pattern in \
  './db:/app/db:ro' \
  './playbooks:/app/playbooks:ro' \
  './audit:/app/audit:rw' \
  './server.py:/app/server.py:ro' \
  './gate.py:/app/gate.py:ro' \
  './audit.py:/app/audit.py:ro' \
  'no-new-privileges:true' \
  'cap_drop:' \
  'pids_limit:'
do
  grep -F "${pattern}" "${COMPOSE_FILE}" >/dev/null || fail "Missing required setting: ${pattern}"
done

# 6. .gitignore checks
for ignored in '.env' 'hermes-data/' 'db/*.db' 'audit/*.jsonl' 'data/raw/'; do
  grep -F "${ignored}" "${GITIGNORE_FILE}" >/dev/null || fail ".gitignore missing: ${ignored}"
done

echo "PASS: All static hardening checks succeeded."

# 7. docker compose config check (using .env.example if .env does not exist)
if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  echo "==> Running docker compose config..."
  if [[ -f "${REPO_ROOT}/.env" ]]; then
    docker compose -f "${COMPOSE_FILE}" config >/dev/null
  else
    docker compose --env-file "${ENV_EXAMPLE}" -f "${COMPOSE_FILE}" config >/dev/null
  fi
  echo "PASS: docker compose config validated cleanly."
else
  echo "INFO: Docker / docker compose not available in this environment; skipped live compose config check."
fi
