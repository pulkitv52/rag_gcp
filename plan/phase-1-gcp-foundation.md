# Phase 1 — GCP Foundation & Terraform Bootstrap

**Objective**: Set up a GCP project with the correct APIs, IAM roles, and a Terraform remote state
backend so that all subsequent phases can be driven by code.

---

## 1.1 GCP Project Setup

### 1.1.1 Create or Select a Project

```bash
# Set your created project ID
gcloud config set project ask-atlas-504009
```

### 1.1.2 Link Billing

Billing must be enabled even on the Free Tier (GCP requires it to activate APIs):
```bash
# List available billing accounts
gcloud billing accounts list

# Link billing to your project
gcloud billing projects link rag-gcp-YOUR-SUFFIX \
  --billing-account=XXXXXX-XXXXXX-XXXXXX
```

---

## 1.2 Enable Required APIs

The following APIs must be enabled before Terraform can provision resources.
Terraform will manage this via `google_project_service` resources, but you need
to enable the Service Usage API first (bootstrap chicken-and-egg):

```bash
gcloud services enable serviceusage.googleapis.com
```

After Terraform is applied (Phase 6), it will enable the rest automatically:
- `run.googleapis.com` — Cloud Run
- `firestore.googleapis.com` — Firestore
- `artifactregistry.googleapis.com` — Docker image registry
- `cloudbuild.googleapis.com` — CI/CD builds
- `iam.googleapis.com` — IAM management
- `firebase.googleapis.com` — Firebase Hosting
- `firebasehosting.googleapis.com` — Firebase Hosting API

---

## 1.3 Authenticate the gcloud CLI

```bash
# Authenticate gcloud for API calls
gcloud auth login

# Set up Application Default Credentials (used by Terraform + Python SDK locally)
gcloud auth application-default login

# Confirm active account and project
gcloud config list
```

---

## 1.4 Terraform State Backend Setup

Terraform stores its state file remotely in a **GCS bucket** to allow team collaboration
and prevent state drift.

### 1.4.1 Create the State Bucket

```bash
# Create a GCS bucket for Terraform remote state
# Bucket names are globally unique – use your project ID as prefix
gcloud storage buckets create gs://rag-gcp-tfstate-YOUR-SUFFIX \
  --location=us-central1 \
  --uniform-bucket-level-access
```

### 1.4.2 Enable Object Versioning (protects state history)

```bash
gcloud storage buckets update gs://rag-gcp-tfstate-YOUR-SUFFIX \
  --versioning
```

### 1.4.3 Terraform Backend Config

This is referenced in `terraform/providers.tf` (created in Phase 6):

```hcl
terraform {
  backend "gcs" {
    bucket = "rag-gcp-tfstate-YOUR-SUFFIX"
    prefix = "terraform/state"
  }
}
```

---

## 1.5 IAM Service Account for Terraform

Create a dedicated service account so Terraform has scoped permissions rather than using
your personal credentials.

```bash
# Create service account
gcloud iam service-accounts create terraform-sa \
  --display-name="Terraform Automation SA"

# Grant required roles
PROJECT_ID=$(gcloud config get-value project)

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:terraform-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/editor"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:terraform-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/iam.securityAdmin"

# Generate a key file (used locally or in CI)
gcloud iam service-accounts keys create terraform-sa-key.json \
  --iam-account="terraform-sa@${PROJECT_ID}.iam.gserviceaccount.com"

# Export it for local use
export GOOGLE_APPLICATION_CREDENTIALS=$(pwd)/terraform-sa-key.json
```

> [!CAUTION]
> Never commit `terraform-sa-key.json` to source control.
> Add it to `.gitignore` immediately.

---

## 1.6 Local Development Credentials

For local backend development, the `google-cloud-firestore` Python SDK will use
Application Default Credentials (ADC):

```bash
# This flow logs you in via the browser and writes credentials to
# ~/.config/gcloud/application_default_credentials.json
gcloud auth application-default login
```

Alternatively, set the service account key directly in your `.env`:

```env
GOOGLE_APPLICATION_CREDENTIALS=/path/to/terraform-sa-key.json
```

The Python SDK (and Terraform) will automatically pick up either method.

---

## 1.7 Project Directory Structure

After Phase 1 the repository layout will be:

```
rag_gcp/
├── backend/           # FastAPI application (unchanged in this phase)
├── frontend/          # Vite + React SPA (unchanged in this phase)
├── plan/              # ← YOU ARE HERE
│   ├── README.md
│   ├── phase-1-gcp-foundation.md
│   ├── phase-2-firestore-migration.md
│   ├── phase-3-vector-migration.md
│   ├── phase-4-containerization.md
│   ├── phase-5-frontend-hosting.md
│   ├── phase-6-terraform-iac.md
│   └── phase-7-cicd.md
├── terraform/         # Created in Phase 6
│   ├── providers.tf
│   ├── variables.tf
│   ├── main.tf
│   └── outputs.tf
├── .env
├── .env.example
├── docker-compose.yml
└── Makefile
```

---

## 1.8 Phase 1 Checklist

- [ ] GCP project created and active
- [ ] Billing linked to project
- [ ] `serviceusage.googleapis.com` manually enabled
- [ ] `gcloud auth login` completed
- [ ] `gcloud auth application-default login` completed
- [ ] GCS state bucket created and versioning enabled
- [ ] Terraform service account created with key file
- [ ] `terraform-sa-key.json` added to `.gitignore`
- [ ] Local `GOOGLE_APPLICATION_CREDENTIALS` env var set

---

## Next Phase

➡️ [Phase 2 — Firestore Migration (NoSQL Models & Auth)](./phase-2-firestore-migration.md)
