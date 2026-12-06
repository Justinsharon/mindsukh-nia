#!/usr/bin/env bash
# Creates the private bucket for kept voice clips (separate research opt-in) and connects the app. Run once in Cloud Shell:
#   scripts/setup_research.sh
# Bucket: asia-south1 (Mumbai), private, uniform access, clips deleted automatically after 730 days (2 years).
# Only the app's service account can write or delete. Clips are stored under a pseudonymous id, never a name.
set -euo pipefail
PROJECT="${PROJECT_ID:-$(gcloud config get-value project)}"
REGION="${REGION:-asia-south1}"
BUCKET="${RESEARCH_BUCKET:-${PROJECT}-voice-research}"
APP_SA=$(gcloud run services describe mindsukh --project "$PROJECT" --region "$REGION" --format='value(spec.template.spec.serviceAccountName)')
APP_SA="${APP_SA:-mindsukh-run@${PROJECT}.iam.gserviceaccount.com}"

if ! gcloud storage buckets describe "gs://${BUCKET}" --project "$PROJECT" >/dev/null 2>&1; then
  echo "Creating gs://${BUCKET} in ${REGION}…"
  gcloud storage buckets create "gs://${BUCKET}" --project "$PROJECT" --location "$REGION" \
    --uniform-bucket-level-access --public-access-prevention --default-storage-class STANDARD
fi
cat > /tmp/lifecycle.json <<'J'
{"rule": [{"action": {"type": "Delete"}, "condition": {"age": 730}}]}
J
gcloud storage buckets update "gs://${BUCKET}" --lifecycle-file /tmp/lifecycle.json --quiet
gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" --member "serviceAccount:${APP_SA}" --role roles/storage.objectAdmin --quiet >/dev/null
gcloud run services update mindsukh --project "$PROJECT" --region "$REGION" --update-env-vars "RESEARCH_BUCKET=${BUCKET}" --quiet >/dev/null
echo
echo "Done. Kept clips go to gs://${BUCKET}/clips/<pseudonymous id>/ (2-year automatic deletion)."
echo "Add RESEARCH_BUCKET=${BUCKET} to server/.env so later deploys keep it."
