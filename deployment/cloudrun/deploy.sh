#!/usr/bin/env bash
# Provision + deploy the Enterprise Multi-Agent System to Google Cloud Run.
# Idempotent: safe to re-run. Requires: gcloud, an authenticated account, billing.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-us-central1}"
REPO="${REPO:-ema}"
SERVICE="${SERVICE:-enterprise-multi-agent}"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${SERVICE}"
RUNTIME_SA="ema-runtime@${PROJECT_ID}.iam.gserviceaccount.com"

echo ">> Enabling required services"
gcloud services enable \
  run.googleapis.com artifactregistry.googleapis.com \
  cloudbuild.googleapis.com secretmanager.googleapis.com --project "$PROJECT_ID"

echo ">> Ensuring Artifact Registry repo"
gcloud artifacts repositories describe "$REPO" --location "$REGION" --project "$PROJECT_ID" >/dev/null 2>&1 || \
gcloud artifacts repositories create "$REPO" --repository-format=docker \
  --location "$REGION" --project "$PROJECT_ID" --description "EMA images"

echo ">> Ensuring runtime service account (least privilege)"
gcloud iam service-accounts describe "$RUNTIME_SA" --project "$PROJECT_ID" >/dev/null 2>&1 || \
gcloud iam service-accounts create ema-runtime --display-name "EMA Cloud Run runtime" --project "$PROJECT_ID"

echo ">> Storing the Anthropic API key in Secret Manager (skip if exists)"
if ! gcloud secrets describe anthropic-api-key --project "$PROJECT_ID" >/dev/null 2>&1; then
  printf '%s' "${ANTHROPIC_API_KEY:?set ANTHROPIC_API_KEY}" | \
    gcloud secrets create anthropic-api-key --data-file=- --project "$PROJECT_ID"
fi
gcloud secrets add-iam-policy-binding anthropic-api-key \
  --member "serviceAccount:${RUNTIME_SA}" --role roles/secretmanager.secretAccessor \
  --project "$PROJECT_ID" >/dev/null

echo ">> Building image with Cloud Build"
gcloud builds submit --tag "${IMAGE}:latest" --project "$PROJECT_ID" .

echo ">> Deploying to Cloud Run"
gcloud run deploy "$SERVICE" \
  --image "${IMAGE}:latest" \
  --region "$REGION" --project "$PROJECT_ID" \
  --service-account "$RUNTIME_SA" \
  --allow-unauthenticated \
  --cpu 1 --memory 1Gi --concurrency 40 --timeout 300 \
  --min-instances 0 --max-instances 10 \
  --set-env-vars "EMA_ENVIRONMENT=production,EMA_LOG_JSON=true,EMA_LLM_PROVIDER=anthropic,EMA_LLM_MODEL=claude-opus-4-8" \
  --set-secrets "ANTHROPIC_API_KEY=anthropic-api-key:latest"

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT_ID" --format 'value(status.url)')"
echo ">> Deployed: $URL"
echo ">> Verifying health"
curl -fsS "${URL}/health" && echo " OK"
