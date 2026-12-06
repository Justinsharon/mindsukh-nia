#!/usr/bin/env bash
# One-time Google Cloud + Firebase setup for MindSukh. Safe to re-run.
# Usage: scripts/setup.sh YOUR_PROJECT_ID
set -euo pipefail
PROJECT="${1:?Usage: scripts/setup.sh YOUR_PROJECT_ID}"
REGION="${REGION:-asia-south1}"     # Mumbai: Cloud Run + Firestore stay in India
SA="mindsukh-run@${PROJECT}.iam.gserviceaccount.com"

echo "==> Using project ${PROJECT}"
gcloud config set project "${PROJECT}" >/dev/null

echo "==> Enabling APIs (takes 1-2 minutes)"
gcloud services enable \
  run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  aiplatform.googleapis.com firestore.googleapis.com iam.googleapis.com \
  firebase.googleapis.com identitytoolkit.googleapis.com \
  logging.googleapis.com cloudtrace.googleapis.com \
  bigquery.googleapis.com cloudscheduler.googleapis.com

echo "==> Firestore (Native mode, ${REGION})"
gcloud firestore databases describe --database="(default)" >/dev/null 2>&1 \
  || gcloud firestore databases create --location="${REGION}" --type=firestore-native

echo "==> Service account for Cloud Run"
gcloud iam service-accounts describe "${SA}" >/dev/null 2>&1 \
  || gcloud iam service-accounts create mindsukh-run --display-name="MindSukh Cloud Run"
for ROLE in roles/aiplatform.user roles/datastore.user roles/logging.logWriter roles/cloudtrace.agent \
            roles/bigquery.dataEditor roles/bigquery.jobUser; do
  gcloud projects add-iam-policy-binding "${PROJECT}" --member="serviceAccount:${SA}" --role="${ROLE}" --condition=None >/dev/null
done

echo "==> Firebase (adds Firebase to the project, creates the web app, deploys locked-down Firestore rules)"
FB="npx -y firebase-tools@latest"
${FB} projects:addfirebase "${PROJECT}" >/dev/null 2>&1 || echo "    (Firebase already on this project)"
APP_ID=$(${FB} apps:list WEB --project "${PROJECT}" 2>/dev/null | grep -o '1:[0-9]*:web:[a-z0-9]*' | head -1 || true)
if [ -z "${APP_ID}" ]; then
  ${FB} apps:create WEB mindsukh-web --project "${PROJECT}" >/dev/null
  APP_ID=$(${FB} apps:list WEB --project "${PROJECT}" | grep -o '1:[0-9]*:web:[a-z0-9]*' | head -1)
fi
API_KEY=$(${FB} apps:sdkconfig WEB "${APP_ID}" --project "${PROJECT}" | grep -o '"apiKey": *"[^"]*"' | sed 's/.*: *"\(.*\)"/\1/')
(cd "$(dirname "$0")/../firebase" && ${FB} deploy --only firestore:rules --project "${PROJECT}" >/dev/null) && echo "    Firestore rules deployed"

ENV_FILE="$(dirname "$0")/../server/.env"
if [ ! -f "${ENV_FILE}" ]; then cp "$(dirname "$0")/../server/.env.example" "${ENV_FILE}"; fi
sed -i.bak -e "s|^GOOGLE_CLOUD_PROJECT=.*|GOOGLE_CLOUD_PROJECT=${PROJECT}|" \
  -e "s|^FIREBASE_API_KEY=.*|FIREBASE_API_KEY=${API_KEY}|" -e "s|^FIREBASE_APP_ID=.*|FIREBASE_APP_ID=${APP_ID}|" \
  -e "s|^FIREBASE_AUTH_DOMAIN=.*|FIREBASE_AUTH_DOMAIN=${PROJECT}.firebaseapp.com|" "${ENV_FILE}" && rm -f "${ENV_FILE}.bak"
if ! grep -q "^TASKS_TOKEN=." "${ENV_FILE}"; then   # shared secret for Cloud Scheduler -> /api/tasks/*
  TOKEN=$(openssl rand -hex 24); sed -i.bak "s|^TASKS_TOKEN=.*|TASKS_TOKEN=${TOKEN}|" "${ENV_FILE}" && rm -f "${ENV_FILE}.bak"
fi

cat <<MSG

Done. Two clicks left in the Firebase console (no CLI for these):
  1. https://console.firebase.google.com/project/${PROJECT}/authentication/providers
     -> Get started -> Email/Password -> turn on "Email link (passwordless sign-in)" -> Save
     -> Add new provider -> Anonymous -> Enable -> Save   (powers the demo buttons)
  2. After your first deploy, add the Cloud Run URL's domain under
     Authentication -> Settings -> Authorized domains.

server/.env now has your project, Firebase web keys and a TASKS_TOKEN.
Optional knowledge base on RAG Engine: pip install --user google-cloud-aiplatform && python3 scripts/build_rag.py ${PROJECT}
Next: scripts/run_local.sh  or  scripts/deploy.sh
MSG
