# Manual Deployment Guide — Atlas Chatbot

> **Project ID**: `ask-atlas-504009`  
> **Region**: `us-central1`  
> **Architecture**: React Vite SPA (Firebase Hosting) + FastAPI (Cloud Run) + Firestore NoSQL

---

## Step 1: Set Active GCP Project & Create State Bucket

Run these commands in **GCP Cloud Shell** or your authenticated terminal:

```bash
# 1. Set active project
gcloud config set project ask-atlas-504009

# 2. Create GCS bucket for Terraform remote state
gcloud storage buckets create gs://ask-atlas-504009-tfstate \
  --location=us-central1 \
  --uniform-bucket-level-access
```

---

## Step 2: Provision Infrastructure with Terraform

```bash
cd terraform

# 1. Initialize Terraform
terraform init

# 2. Review resources to be created
terraform plan

# 3. Provision resources (APIs, Firestore, Artifact Registry, Cloud Run, IAM)
terraform apply
```

---

## Step 3: Build & Deploy Backend Container to Cloud Run

```bash
# 1. Authenticate Docker with Artifact Registry
gcloud auth configure-docker us-central1-docker.pkg.dev

# 2. Build backend Docker image
docker build -t us-central1-docker.pkg.dev/ask-atlas-504009/rag-backend-repo/atlas-backend:latest ./backend

# 3. Push image to Artifact Registry
docker push us-central1-docker.pkg.dev/ask-atlas-504009/rag-backend-repo/atlas-backend:latest

# 4. Deploy to Cloud Run
gcloud run deploy rag-backend \
  --image=us-central1-docker.pkg.dev/ask-atlas-504009/rag-backend-repo/atlas-backend:latest \
  --platform=managed \
  --region=us-central1 \
  --allow-unauthenticated \
  --memory=1Gi \
  --cpu=1 \
  --min-instances=0 \
  --max-instances=3 \
  --project=ask-atlas-504009 \
  --set-env-vars="GCP_PROJECT_ID=ask-atlas-504009,FIRESTORE_DATABASE_ID=(default),GEMINI_MODEL=gemini/gemini-3.5-flash"
```

---

## Step 4: Build & Deploy Frontend to Firebase Hosting

```bash
cd frontend

# 1. Build production static bundle
npm run build

# 2. Deploy to Firebase Hosting
npx firebase deploy --only hosting --project ask-atlas-504009
```

---

## Verification & Live URLs

- **Frontend Application URL**: `https://ask-atlas-504009.web.app` (and `https://ask-atlas-504009.firebaseapp.com`)
- **Backend API URL**: Cloud Run HTTPS endpoint returned by `gcloud run services describe rag-backend --region=us-central1 --format="value(status.url)"`
- **Firestore Console**: [console.cloud.google.com/firestore](https://console.cloud.google.com/firestore)
