#!/usr/bin/env bash
# Run MindSukh on your laptop. With Google Cloud: real Nia voice + Firestore (needs `gcloud auth application-default login`).
# Without: OFFLINE=1 scripts/run_local.sh  (in-memory store, phrase-only triage, Nia replies with safe fallbacks).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d server/.venv ] || python3 -m venv server/.venv
server/.venv/bin/pip install -q -r server/requirements.txt
(cd web && [ -d node_modules ] || npm install) && (cd web && npm run build)
export OFFLINE="${OFFLINE:+true}"; export OFFLINE="${OFFLINE:-false}"
echo "Open http://localhost:8080"
cd server && exec .venv/bin/uvicorn main:app --port 8080 --reload
