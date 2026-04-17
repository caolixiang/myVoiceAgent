#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

LOCAL_DEPLOY_CONFIG="${REPO_ROOT}/.deploy.local"
if [[ -f "${LOCAL_DEPLOY_CONFIG}" ]]; then
  # shellcheck source=/dev/null
  source "${LOCAL_DEPLOY_CONFIG}"
fi

VPS_HOST="${VPS_HOST:-ubuntu@example-host}"
VPS_APP_DIR="${VPS_APP_DIR:-/home/ubuntu/grok-agent}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519_tencent}"

SSH_OPTS=(
  -o StrictHostKeyChecking=accept-new
)

if [[ -f "${SSH_KEY}" ]]; then
  SSH_OPTS+=(-i "${SSH_KEY}")
fi

RSYNC_RSH="ssh ${SSH_OPTS[*]}"

cd "${REPO_ROOT}"

if [[ ! -f ".env.vps" ]]; then
  echo ".env.vps is missing in the repo root. Copy deploy/self-hosted/.env.vps.example to .env.vps and fill it once." >&2
  exit 1
fi

rsync -az --delete \
  --exclude '.git' \
  --exclude '.venv' \
  --exclude '__pycache__' \
  --exclude '.pytest_cache' \
  --exclude '.ruff_cache' \
  --exclude '.mypy_cache' \
  --exclude '.env.local' \
  --exclude '.env' \
  --exclude '.DS_Store' \
  -e "${RSYNC_RSH}" \
  "${REPO_ROOT}/" "${VPS_HOST}:${VPS_APP_DIR}/"

ssh "${SSH_OPTS[@]}" "${VPS_HOST}" "
  set -e
  cd '${VPS_APP_DIR}'
  if docker ps -a --format '{{.Names}}' | grep -qx 'grok-agent'; then
    docker stop -t 20 grok-agent >/dev/null || true
    docker rm grok-agent >/dev/null || true
  fi
  if ! docker compose -f deploy/self-hosted/docker-compose.agent.yml up -d --build >/tmp/grok-agent-deploy.log 2>&1; then
    tail -n 200 /tmp/grok-agent-deploy.log >&2
    exit 1
  fi
  docker compose -f deploy/self-hosted/docker-compose.agent.yml ps
  echo '---'
  tail -n 60 /tmp/grok-agent-deploy.log
"
