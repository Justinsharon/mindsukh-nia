#!/usr/bin/env bash
# Build and deploy MindSukh to Cloud Run (one container: web app + Nia + APIs). ~5-8 minutes.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source server/.env; set +a
PROJECT="${GOOGLE_CLOUD_PROJECT:?Run scripts/setup.sh first}"
REGION="${REGION:-asia-south1}"
SA="mindsukh-run@${PROJECT}.iam.gserviceaccount.com"

# One instance on purpose: live voice sessions, chat sessions and handoff watchers live in memory.
gcloud run deploy mindsukh --project "${PROJECT}" --region "${REGION}" --source . \
  --service-account "${SA}" --allow-unauthenticated \
  --min-instances 1 --max-instances 1 --no-cpu-throttling --cpu 1 --memory 1Gi \
  --timeout 3600 --session-affinity --concurrency 40 \
  --set-env-vars "^@^GOOGLE_CLOUD_PROJECT=${PROJECT}@GOOGLE_CLOUD_LOCATION=${GOOGLE_CLOUD_LOCATION:-global}@GOOGLE_GENAI_USE_ENTERPRISE=true@LIVE_MODEL_LOCATION=${LIVE_MODEL_LOCATION:-us-central1}@LIVE_MODEL=${LIVE_MODEL}@TEXT_MODEL=${TEXT_MODEL}@TRIAGE_MODEL=${TRIAGE_MODEL}@NIA_VOICE=${NIA_VOICE:-Aoede}@ALLOWED_DOMAINS=${ALLOWED_DOMAINS}@DEMO_MODE=${DEMO_MODE:-true}@HANDOFF_TIMEOUT_S=${HANDOFF_TIMEOUT_S:-60}@OFFLINE=false@FIREBASE_API_KEY=${FIREBASE_API_KEY}@FIREBASE_APP_ID=${FIREBASE_APP_ID}@FIREBASE_AUTH_DOMAIN=${FIREBASE_AUTH_DOMAIN}@RAG_CORPUS=${RAG_CORPUS:-}@BQ_DATASET=${BQ_DATASET:-mindsukh}@TASKS_TOKEN=${TASKS_TOKEN:-}@VOICE_TONE=${VOICE_TONE:-true}@COMPANY=${COMPANY:-acme}@DEMO_LIBRARY=${DEMO_LIBRARY:-true}@CRISIS_TEAM_NUMBER=${CRISIS_TEAM_NUMBER:-}@VAD_SILENCE_MS=${VAD_SILENCE_MS:-500}@ICE_SERVERS=${ICE_SERVERS:-}@CHAT_THINKING=${CHAT_THINKING:-low}@FAST_THINKING=${FAST_THINKING:-minimal}@VOICE_RESEARCH=${VOICE_RESEARCH:-false}@VOICE_RESEARCH_URL=${VOICE_RESEARCH_URL:-}@RESEARCH_BUCKET=${RESEARCH_BUCKET:-}"

URL=$(gcloud run services describe mindsukh --project "${PROJECT}" --region "${REGION}" --format='value(status.url)')
echo; echo "Live at: ${URL}"
echo "Health: $(curl -s "${URL}/api/health")"
# Scheduled jobs: nightly BigQuery aggregates (02:00 IST) and daily follow-ups + nudges (10:00 IST)
if [ -n "${TASKS_TOKEN:-}" ]; then
  for JOB in "nightly|0 2 * * *" "daily|0 10 * * *"; do
    NAME="${JOB%%|*}"; CRON="${JOB#*|}"
    COMMON=(--location "${REGION}" --schedule "${CRON}" --time-zone "Asia/Kolkata" --uri "${URL}/api/tasks/${NAME}" \
            --http-method POST --attempt-deadline 300s)
    if gcloud scheduler jobs describe "mindsukh-${NAME}" --location "${REGION}" >/dev/null 2>&1; then
      gcloud scheduler jobs update http "mindsukh-${NAME}" "${COMMON[@]}" --update-headers "X-Tasks-Token=${TASKS_TOKEN}" >/dev/null \
        || echo "Scheduler: could not update mindsukh-${NAME} (the existing job keeps running)"
    else
      gcloud scheduler jobs create http "mindsukh-${NAME}" "${COMMON[@]}" --headers "X-Tasks-Token=${TASKS_TOKEN}" >/dev/null
    fi
    echo "Scheduler: mindsukh-${NAME} (${CRON} IST)"
  done
fi
echo "Remember: add ${URL#https://} to Firebase Authentication -> Settings -> Authorized domains (once)."
