#!/usr/bin/env bash

# Install dependencies only. Starting services and seeding data are separate steps.
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -z "${PYTHON:-}" ]]; then
    if command -v python3.12 >/dev/null 2>&1; then
        PYTHON=python3.12
    else
        PYTHON=python3
    fi
fi

for command_name in "$PYTHON" node npm; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        echo "Error: $command_name is required. Install Python 3.12 (with venv) and Node.js 22 (with npm)." >&2
        exit 1
    fi
done

PYTHON_VERSION="$("$PYTHON" -c '
import sys
if not (3, 10) <= sys.version_info[:2] < (3, 14):
    sys.exit("Error: these dependency pins require Python 3.10-3.13; use Python 3.12.")
print(f"{sys.version_info.major}.{sys.version_info.minor}")
')"
node -e '
if (Number(process.versions.node.split(".")[0]) < 18) {
    console.error("Error: Node.js 18+ is required; use Node.js 22.");
    process.exit(1);
}
'

if [[ -e backend/venv ]]; then
    if [[ ! -x backend/venv/bin/python ]]; then
        echo "Error: backend/venv is incomplete. Move it aside and rerun setup." >&2
        exit 1
    fi
    VENV_VERSION="$(backend/venv/bin/python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
    if [[ "$VENV_VERSION" != "$PYTHON_VERSION" ]]; then
        echo "Error: backend/venv uses Python $VENV_VERSION, but setup selected $PYTHON_VERSION." >&2
        echo "Choose a matching PYTHON executable, or move backend/venv aside and rerun setup." >&2
        exit 1
    fi
else
    "$PYTHON" -m venv backend/venv
fi

echo "Installing backend dependencies with Python $PYTHON_VERSION..."
backend/venv/bin/python -m pip install \
    -r backend/requirements.txt -r backend/requirements-dev.txt
backend/venv/bin/python -m pip check

echo "Installing frontend dependencies from package-lock.json..."
npm --prefix frontend ci --include=dev

echo "Setup complete. No servers were started and no database was seeded."
echo "Backend: cd \"$ROOT_DIR/backend\" && source venv/bin/activate && uvicorn app.main:app --reload"
echo "Frontend: cd \"$ROOT_DIR/frontend\" && npm run dev"
echo "After starting the backend, seed demo data separately with: python -m app.utils.seed_data"
