#!/bin/bash
set -e

export PATH="/home/pulkitv52/.google-cloud-sdk/bin:$PATH"

echo "Configuring Docker Auth..."
gcloud auth configure-docker gcr.io --quiet

echo "Building Executor Container Image..."
/usr/bin/docker build -t gcr.io/ask-atlas-504009/rag-executor:latest /home/pulkitv52/rag_gcp/executor/

echo "Pushing Executor Container Image..."
/usr/bin/docker push gcr.io/ask-atlas-504009/rag-executor:latest

echo "Deploying rag-executor to GCP Cloud Run..."
gcloud run deploy rag-executor \
  --image gcr.io/ask-atlas-504009/rag-executor:latest \
  --region us-central1 \
  --memory 1Gi \
  --cpu 1.0 \
  --allow-unauthenticated \
  --quiet

echo "Executor Sandbox Deployed Successfully!"
