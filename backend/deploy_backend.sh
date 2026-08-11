#!/bin/bash
set -e
export PATH="/home/pulkitv52/.google-cloud-sdk/bin:$PATH"

echo "Configuring Docker Auth..."
gcloud auth configure-docker gcr.io --quiet

echo "Building Container Image..."
/usr/bin/docker build -t gcr.io/ask-atlas-504009/rag-backend:latest /home/pulkitv52/rag_gcp/backend/

echo "Pushing Container Image..."
/usr/bin/docker push gcr.io/ask-atlas-504009/rag-backend:latest

echo "Deploying to GCP Cloud Run..."
gcloud run deploy rag-backend \
  --image gcr.io/ask-atlas-504009/rag-backend:latest \
  --region us-central1 \
  --quiet

echo "Deployment Successful!"
