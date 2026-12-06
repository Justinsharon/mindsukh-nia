#!/usr/bin/env bash
# Deploys the Kintsugi DAM research service (shadow mode) and connects the app to it. Run once in Cloud Shell:
#   scripts/deploy_voice.sh            → builds + deploys mindsukh-voice, lets only the app call it, sets VOICE_RESEARCH_URL
#   then switch it on:  gcloud run services update mindsukh --region asia-south1 --update-env-vars VOICE_RESEARCH=true
# Cost: scales to zero; ~2 vCPU / 4 GiB only while scoring a clip (a few seconds per opted-in call).
set -euo pipefail
PROJECT="${PROJECT_ID:-$(gcloud config get-value project)}"
REGION="${REGION:-asia-south1}"
SA="mindsukh-run@${PROJECT}.iam.gserviceaccount.com"
APP_SA=$(gcloud run services describe mindsukh --project "$PROJECT" --region "$REGION" --format='value(spec.template.spec.serviceAccountName)')
APP_SA="${APP_SA:-$SA}"

echo "Building and deploying mindsukh-voice (the image bakes in the 736 MB DAM checkpoint; first build ~10 min)…"
gcloud run deploy mindsukh-voice --project "$PROJECT" --region "$REGION" --source voice \
  --no-allow-unauthenticated --cpu 2 --memory 4Gi --min-instances 0 --max-instances 2 \
  --concurrency 1 --timeout 300 --cpu-boost --quiet

URL=$(gcloud run services describe mindsukh-voice --project "$PROJECT" --region "$REGION" --format='value(status.url)')
echo "Only the MindSukh app (${APP_SA}) may call it…"
gcloud run services add-iam-policy-binding mindsukh-voice --project "$PROJECT" --region "$REGION" \
  --member "serviceAccount:${APP_SA}" --role roles/run.invoker --quiet >/dev/null
gcloud run services update mindsukh --project "$PROJECT" --region "$REGION" --update-env-vars "VOICE_RESEARCH_URL=${URL}" --quiet >/dev/null
echo
echo "Voice research service: ${URL} (private)"
echo "Still OFF in the app. To switch on shadow mode after your clinical lead approves the consent wording:"
echo "  gcloud run services update mindsukh --region ${REGION} --update-env-vars VOICE_RESEARCH=true"
