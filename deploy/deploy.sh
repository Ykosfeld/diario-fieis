#!/usr/bin/env bash
# Deploy remoto do Livro dos FIEIS para o Raspberry Pi via Git + SSH.
#
# Uso:
#   ./deploy/deploy.sh pi@raspberrypi
#   PI_HOST=pi ./deploy/deploy.sh
#   PI_HOST=pi@192.168.0.50 PI_DIR=/home/pi/diario-fieis ./deploy/deploy.sh --deps
#
# Dica: você pode salvar PI_HOST, PI_DIR e PI_SERVICE em um arquivo `.deploy.env`
# na raiz do projeto (ignorado pelo git).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

if [[ -f "$PROJECT_ROOT/.deploy.env" ]]; then
  # shellcheck disable=SC1091
  source "$PROJECT_ROOT/.deploy.env"
fi

FORCE_DEPS=0
SKIP_PUSH=0
POSITIONAL_HOST=""

for arg in "$@"; do
  case "$arg" in
    --deps)
      FORCE_DEPS=1
      ;;
    --no-push)
      SKIP_PUSH=1
      ;;
    -h|--help)
      sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      POSITIONAL_HOST="$arg"
      ;;
  esac
done

PI_HOST="${POSITIONAL_HOST:-${PI_HOST:-}}"
PI_DIR="${PI_DIR:-~/diario-fieis}"
PI_SERVICE="${PI_SERVICE:-diario-fieis}"
PI_PORT="${PI_PORT:-8000}"

if [[ -z "$PI_HOST" ]]; then
  echo "Erro: informe o host SSH do Raspberry Pi." >&2
  echo "Exemplo: ./deploy/deploy.sh pi@raspberrypi" >&2
  echo "Ou crie .deploy.env com: PI_HOST=pi@raspberrypi" >&2
  exit 1
fi

cd "$PROJECT_ROOT"

if [[ -n "$(git status --porcelain)" ]]; then
  echo "Aviso: há alterações locais não commitadas. Faça commit antes do deploy." >&2
  git status -s >&2
  exit 1
fi

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
if [[ "$SKIP_PUSH" -eq 0 ]]; then
  echo "==> Enviando branch '$BRANCH' para o GitHub..."
  git push origin "$BRANCH"
fi

echo "==> Atualizando '$PI_HOST' ($PI_DIR)..."
ssh "$PI_HOST" bash -s -- "$PI_DIR" "$PI_SERVICE" "$PI_PORT" "$FORCE_DEPS" "$BRANCH" <<'REMOTE_EOF'
set -euo pipefail

PI_DIR="$1"
PI_SERVICE="$2"
PI_PORT="$3"
FORCE_DEPS="$4"
BRANCH="$5"

# Expande "~/" caso passado literalmente
PI_DIR="${PI_DIR/#\~/$HOME}"
cd "$PI_DIR"

OLD_HEAD="$(git rev-parse HEAD)"
git fetch origin "$BRANCH"
git pull --ff-only origin "$BRANCH"
NEW_HEAD="$(git rev-parse HEAD)"

NEEDS_DEPS="$FORCE_DEPS"
if [[ "$OLD_HEAD" != "$NEW_HEAD" ]] && git diff --name-only "$OLD_HEAD" "$NEW_HEAD" | grep -qx "pyproject.toml"; then
  NEEDS_DEPS=1
fi

if [[ "$NEEDS_DEPS" -eq 1 ]]; then
  echo "==> Dependências alteradas; atualizando ambiente Python no Pi..."
  if [[ -x ".venv/bin/pip" ]]; then
    .venv/bin/pip install -e .
  elif command -v uv >/dev/null 2>&1; then
    uv sync --no-dev
  else
    echo "Erro: nem .venv/bin/pip nem uv encontrados em $PI_DIR." >&2
    exit 1
  fi
fi

echo "==> Reiniciando serviço systemd '$PI_SERVICE'..."
sudo systemctl restart "$PI_SERVICE"
sleep 2

if ! systemctl is-active --quiet "$PI_SERVICE"; then
  echo "Erro: serviço '$PI_SERVICE' não subiu corretamente:" >&2
  journalctl -u "$PI_SERVICE" -n 30 --no-pager >&2
  exit 1
fi

echo "==> Verificando /api/health..."
if command -v curl >/dev/null 2>&1; then
  curl -fsS "http://127.0.0.1:${PI_PORT}/api/health"
  echo ""
fi

echo "==> Deploy concluído com sucesso (${OLD_HEAD:0:7} -> ${NEW_HEAD:0:7})."
REMOTE_EOF
