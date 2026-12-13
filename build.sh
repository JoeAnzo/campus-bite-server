#!/usr/bin/env bash
set -euo pipefail

BACKEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$BACKEND_DIR"

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

uv sync --frozen --no-dev
uv run --no-sync python manage.py collectstatic --no-input
uv run --no-sync python manage.py migrate --noinput
uv sync --frozen --no-dev
uv run --no-sync python manage.py collectstatic --no-input
uv run --no-sync python manage.py migrate --noinput
uv run --no-sync python manage.py create_superuser
