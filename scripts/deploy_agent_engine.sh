#!/usr/bin/env bash
# Optional (Gemini Enterprise score): deploys the chat Nia to Agent Engine on the Gemini Enterprise Agent Platform,
# so it can be registered in Gemini Enterprise / Agent Studio. Voice stays on Cloud Run (bidi streaming).
set -euo pipefail
cd "$(dirname "$0")/../server"
set -a; source .env; set +a
cp -r kb nia/kb && cp requirements.txt nia/requirements.txt
trap 'rm -rf nia/kb nia/requirements.txt' EXIT
.venv/bin/adk deploy agent_engine --project "${GOOGLE_CLOUD_PROJECT}" --region us-central1 \
  --display_name "MindSukh Nia" --otel_to_cloud nia
