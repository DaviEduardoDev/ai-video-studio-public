#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SSH=(ssh -F "${SSH_CONFIG:-$HOME/.ssh/config}")
RSYNC_SSH="ssh -F ${SSH_CONFIG:-$HOME/.ssh/config}"
VPS_TARGET="${VPS_HOST:-vps}:${VPS_REMOTE_DIR:-~/studio-integrations}"
PUBLIC_URL="${PUBLIC_BASE_URL:-https://integrations.example.com}"

echo "==> Validando testes locais..."
(cd "$ROOT" && "$ROOT/.venv/bin/python" -m pytest -q tests/test_api.py)

echo "==> Enviando código para $VPS_TARGET..."
if [ "${1:-}" = "--with-secrets" ]; then
  rsync -az --delete --exclude .venv --exclude __pycache__ --exclude .pytest_cache \
    -e "$RSYNC_SSH" "$ROOT/" "$VPS_TARGET/"
  "${SSH[@]}" "${VPS_HOST:-vps}" "chmod 700 ${VPS_REMOTE_DIR:-~/studio-integrations}/data && chmod 600 ${VPS_REMOTE_DIR:-~/studio-integrations}/.env ${VPS_REMOTE_DIR:-~/studio-integrations}/data/*"
else
  rsync -az --delete --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude .env --exclude data \
    -e "$RSYNC_SSH" "$ROOT/" "$VPS_TARGET/"
fi

echo "==> Recriando container na VPS..."
"${SSH[@]}" "${VPS_HOST:-vps}" "set -eu; cd ${VPS_REMOTE_DIR:-~/studio-integrations} && sudo docker compose up -d --build --force-recreate --wait --wait-timeout 180"

echo "==> Validando saúde local e HTTPS..."
"${SSH[@]}" "${VPS_HOST:-vps}" 'curl -fsS http://127.0.0.1:5017/healthz >/dev/null'
curl -fsS "${PUBLIC_URL%/}/healthz"
echo
echo "Deploy concluído!"
