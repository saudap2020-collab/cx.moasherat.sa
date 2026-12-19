#!/usr/bin/env bash
# One-time setup for .github/workflows/deploy.yml. Safe to re-run.
#
# Creates expo-website-deployer and lets GitHub Actions in Moasherat/expo-website (and only
# that repo) act as it through the org identity pool in moasherat-bootstrap. It can push to
# the expo-website registry, update the expo-website Cloud Run service, and run revisions as
# the service's own account; nothing else in the project.
set -euo pipefail

PROJECT=performance-measuring-platform
REGION=me-central2
REPO=Moasherat/expo-website
POOL=projects/619764813820/locations/global/workloadIdentityPools/github
DEPLOYER=expo-website-deployer@$PROJECT.iam.gserviceaccount.com
RUNTIME=expo-website@$PROJECT.iam.gserviceaccount.com

# create can report "already exists" when gcloud retries a request that had already succeeded,
# so check again before giving up.
gcloud iam service-accounts describe "$DEPLOYER" --project="$PROJECT" >/dev/null 2>&1 ||
  gcloud iam service-accounts create expo-website-deployer --project="$PROJECT" \
    --display-name="GitHub Actions deployer for expo-website" ||
  gcloud iam service-accounts describe "$DEPLOYER" --project="$PROJECT" >/dev/null

gcloud artifacts repositories add-iam-policy-binding expo-website --location="$REGION" --project="$PROJECT" \
  --member="serviceAccount:$DEPLOYER" --role=roles/artifactregistry.writer --condition=None >/dev/null

gcloud run services add-iam-policy-binding expo-website --region="$REGION" --project="$PROJECT" \
  --member="serviceAccount:$DEPLOYER" --role=roles/run.developer >/dev/null

gcloud iam service-accounts add-iam-policy-binding "$RUNTIME" --project="$PROJECT" \
  --member="serviceAccount:$DEPLOYER" --role=roles/iam.serviceAccountUser >/dev/null

gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER" --project="$PROJECT" \
  --member="principalSet://iam.googleapis.com/$POOL/attribute.repository/$REPO" \
  --role=roles/iam.workloadIdentityUser >/dev/null

echo "Done: GitHub Actions in $REPO can deploy as $DEPLOYER"
