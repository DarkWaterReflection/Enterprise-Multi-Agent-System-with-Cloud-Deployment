#!/usr/bin/env bash
# Alternative target (Option B): Azure Container Apps.
# Requires: az CLI (with containerapp extension), an authenticated subscription.
set -euo pipefail

RG="${RG:-ema-rg}"
LOCATION="${LOCATION:-eastus}"
ACR="${ACR:?set ACR (globally unique registry name)}"
ENVIRONMENT="${ENVIRONMENT:-ema-env}"
APP="${APP:-enterprise-multi-agent}"
IMAGE="${ACR}.azurecr.io/${APP}:latest"

echo ">> Resource group + ACR"
az group create -n "$RG" -l "$LOCATION" -o none
az acr create -g "$RG" -n "$ACR" --sku Basic --admin-enabled false -o none

echo ">> Build image in ACR (no local Docker needed)"
az acr build -r "$ACR" -t "${APP}:latest" -f deployment/Dockerfile .

echo ">> Container Apps environment"
az containerapp env create -g "$RG" -n "$ENVIRONMENT" -l "$LOCATION" -o none

echo ">> Deploy with system-assigned managed identity + ACR pull"
az containerapp create -g "$RG" -n "$APP" \
  --environment "$ENVIRONMENT" \
  --image "$IMAGE" \
  --registry-server "${ACR}.azurecr.io" \
  --system-assigned \
  --target-port 8080 --ingress external \
  --min-replicas 0 --max-replicas 10 \
  --cpu 1.0 --memory 2.0Gi \
  --env-vars EMA_ENVIRONMENT=production EMA_LOG_JSON=true EMA_LLM_PROVIDER=anthropic EMA_LLM_MODEL=claude-opus-4-8 \
  --secrets anthropic-key="${ANTHROPIC_API_KEY:?set ANTHROPIC_API_KEY}" \
  --secret-volume-mount /mnt/secrets -o none

# Map the secret to the env var the app reads.
az containerapp update -g "$RG" -n "$APP" \
  --set-env-vars ANTHROPIC_API_KEY=secretref:anthropic-key -o none

# Grant the app's managed identity pull rights on ACR.
PRINCIPAL_ID="$(az containerapp show -g "$RG" -n "$APP" --query identity.principalId -o tsv)"
ACR_ID="$(az acr show -g "$RG" -n "$ACR" --query id -o tsv)"
az role assignment create --assignee "$PRINCIPAL_ID" --role AcrPull --scope "$ACR_ID" -o none

URL="https://$(az containerapp show -g "$RG" -n "$APP" --query properties.configuration.ingress.fqdn -o tsv)"
echo ">> Deployed: $URL"
curl -fsS "${URL}/health" && echo " OK"
