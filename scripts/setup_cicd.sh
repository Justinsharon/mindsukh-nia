#!/usr/bin/env bash
# Continuous deployment: every push to main on GitHub → Cloud Build → new Cloud Run revision.
# Before running: deploy once with scripts/deploy.sh, and connect the GitHub repo in the console:
#   https://console.cloud.google.com/cloud-build/triggers;region=asia-south1/connect  → GitHub (Cloud Build GitHub App) → pick the repo
# Usage: scripts/setup_cicd.sh GITHUB_OWNER REPO_NAME
set -euo pipefail
OWNER="${1:?Usage: scripts/setup_cicd.sh GITHUB_OWNER REPO_NAME}"; REPO="${2:?repo name}"
PROJECT=$(gcloud config get-value project 2>/dev/null); REGION="${REGION:-asia-south1}"
NUM=$(gcloud projects describe "${PROJECT}" --format='value(projectNumber)')
BUILD_SA="mindsukh-build@${PROJECT}.iam.gserviceaccount.com"; RUN_SA="mindsukh-run@${PROJECT}.iam.gserviceaccount.com"

echo "==> Build service account"
gcloud iam service-accounts describe "${BUILD_SA}" >/dev/null 2>&1 \
  || gcloud iam service-accounts create mindsukh-build --display-name="MindSukh Cloud Build"
for ROLE in roles/run.admin roles/artifactregistry.writer roles/logging.logWriter roles/storage.objectViewer; do
  gcloud projects add-iam-policy-binding "${PROJECT}" --member="serviceAccount:${BUILD_SA}" --role="${ROLE}" --condition=None >/dev/null
done
gcloud iam service-accounts add-iam-policy-binding "${RUN_SA}" --member="serviceAccount:${BUILD_SA}" --role=roles/iam.serviceAccountUser >/dev/null
gcloud artifacts repositories describe cloud-run-source-deploy --location "${REGION}" >/dev/null 2>&1 \
  || gcloud artifacts repositories create cloud-run-source-deploy --repository-format=docker --location "${REGION}"

echo "==> Trigger: push to main → cloudbuild.yaml"
gcloud builds triggers describe mindsukh-main --region "${REGION}" >/dev/null 2>&1 \
  || gcloud builds triggers create github --name=mindsukh-main --region "${REGION}" \
       --repo-owner="${OWNER}" --repo-name="${REPO}" --branch-pattern='^main$' \
       --build-config=cloudbuild.yaml --service-account="projects/${PROJECT}/serviceAccounts/${BUILD_SA}"
echo "Done. Push to main and watch: https://console.cloud.google.com/cloud-build/builds;region=${REGION}?project=${PROJECT}"
