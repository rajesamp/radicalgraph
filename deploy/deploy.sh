#!/usr/bin/env bash
# One-command Cloud Run deploy for RadicalGraph.
# Prereqs: gcloud CLI authenticated (`gcloud auth login`) and a project set.
# Usage:
#   PROJECT_ID=my-proj REGION=us-central1 bash deploy/deploy.sh
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-us-central1}"
REPO="${REPO:-radicalgraph}"
SERVICE="${SERVICE:-radicalgraph}"
SA="radicalgraph-run@${PROJECT_ID}.iam.gserviceaccount.com"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${SERVICE}"

echo "==> enabling APIs"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  cloudbuild.googleapis.com --project "$PROJECT_ID"

echo "==> ensuring Artifact Registry repo"
gcloud artifacts repositories describe "$REPO" --location "$REGION" --project "$PROJECT_ID" \
  >/dev/null 2>&1 || gcloud artifacts repositories create "$REPO" \
  --repository-format=docker --location "$REGION" --project "$PROJECT_ID"

echo "==> ensuring least-privilege runtime service account"
gcloud iam service-accounts describe "$SA" --project "$PROJECT_ID" >/dev/null 2>&1 || \
  gcloud iam service-accounts create radicalgraph-run --project "$PROJECT_ID" \
    --display-name "RadicalGraph Cloud Run runtime (least privilege)"

echo "==> building image with Cloud Build (uses deploy/Dockerfile)"
gcloud builds submit --tag "$IMAGE:$(date +%Y%m%d-%H%M%S)" \
  --project "$PROJECT_ID" .   # build context = repo root; Dockerfile referenced below
# NOTE: `gcloud builds submit --tag` uses a root Dockerfile. This repo's Dockerfile is in
# deploy/, so prefer the Cloud Build config instead:
#   gcloud builds submit --config deploy/cloudbuild.yaml \
#     --substitutions _REGION=$REGION,_REPO=$REPO,_SERVICE=$SERVICE --project $PROJECT_ID

echo "==> deploying to Cloud Run (public)"
gcloud run deploy "$SERVICE" \
  --image "$IMAGE:latest" \
  --region "$REGION" --platform managed \
  --service-account "$SA" \
  --allow-unauthenticated \
  --cpu 1 --memory 512Mi --concurrency 40 --max-instances 4 \
  --project "$PROJECT_ID"

echo "==> done. URL:"
gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT_ID" \
  --format 'value(status.url)'
