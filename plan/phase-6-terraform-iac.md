# Phase 6 — Terraform Infrastructure as Code

**Objective**: Define all GCP resources declaratively in Terraform so that the
entire cloud environment can be created, updated, or destroyed with a single command.

---

## 6.1 Terraform Directory Layout

```
rag_gcp/
└── terraform/
    ├── providers.tf     # Provider config + GCS remote backend
    ├── variables.tf     # All input variables + sensitive defaults
    ├── main.tf          # Core GCP resources
    └── outputs.tf       # Exported values (Cloud Run URL, registry URL)
```

---

## 6.2 `terraform/providers.tf`

```hcl
terraform {
  required_version = ">= 1.7"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 5.0"
    }
  }

  # Remote state stored in GCS (bucket created in Phase 1)
  backend "gcs" {
    bucket = "rag-gcp-tfstate-YOUR-SUFFIX"
    prefix = "terraform/state"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

provider "google-beta" {
  project = var.project_id
  region  = var.region
}
```

---

## 6.3 `terraform/variables.tf`

```hcl
variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP region for all resources"
  type        = string
  default     = "us-central1"
}

variable "backend_image" {
  description = "Full Docker image URL for the FastAPI backend"
  type        = string
  # Will be set after Phase 4 push
  # Example: us-central1-docker.pkg.dev/my-project/rag-backend-repo/rag-backend:latest
}

variable "gemini_api_key" {
  description = "Google Gemini API Key"
  type        = string
  sensitive   = true
}

variable "nvidia_nim_api_key" {
  description = "NVIDIA NIM API Key"
  type        = string
  sensitive   = true
}

variable "nvidia_nim_api_base" {
  description = "NVIDIA NIM API Base URL"
  type        = string
  default     = "https://integrate.api.nvidia.com/v1"
}

variable "nvidia_model" {
  description = "NVIDIA model identifier for LiteLLM"
  type        = string
  default     = "openai/gpt-oss-20b"
}

variable "gemini_model" {
  description = "Gemini model identifier for LiteLLM"
  type        = string
  default     = "gemini/gemini-2.5-flash"
}

variable "jwt_secret_key" {
  description = "Secret key for signing JWT tokens"
  type        = string
  sensitive   = true
}

variable "cors_origins" {
  description = "Comma-separated list of allowed CORS origins"
  type        = string
  # Updated after Firebase Hosting deploy in Phase 5
  default     = "http://localhost:5175"
}

variable "assistant_system_prompt" {
  description = "System prompt for the RAG assistant"
  type        = string
  default     = "You are Atlas, a helpful RAG application assistant. Give clear, accurate, concise answers and preserve useful context across turns."
}

variable "cloud_run_min_instances" {
  description = "Minimum Cloud Run instances (0 = scale-to-zero)"
  type        = number
  default     = 0
}

variable "cloud_run_max_instances" {
  description = "Maximum Cloud Run instances"
  type        = number
  default     = 3
}

variable "cloud_run_memory" {
  description = "Memory allocated per Cloud Run instance"
  type        = string
  default     = "1Gi"
}
```

### `terraform.tfvars` (local, **never committed**)

```hcl
project_id         = "rag-gcp-YOUR-SUFFIX"
backend_image      = "us-central1-docker.pkg.dev/rag-gcp-YOUR-SUFFIX/rag-backend-repo/rag-backend:latest"
gemini_api_key     = "your-gemini-key"
nvidia_nim_api_key = "your-nvidia-key"
jwt_secret_key     = "your-strong-random-secret"
cors_origins       = "https://rag-gcp-YOUR-SUFFIX.web.app"
```

Add to `.gitignore`:
```
terraform/.terraform/
terraform/*.tfvars
terraform/*.tfstate
terraform/*.tfstate.backup
```

---

## 6.4 `terraform/main.tf`

```hcl
# ─── Enable Required APIs ────────────────────────────────────────────────────
locals {
  required_apis = [
    "run.googleapis.com",
    "firestore.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudbuild.googleapis.com",
    "iam.googleapis.com",
    "firebase.googleapis.com",
    "firebasehosting.googleapis.com",
  ]
}

resource "google_project_service" "apis" {
  for_each           = toset(local.required_apis)
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# ─── Artifact Registry ───────────────────────────────────────────────────────
resource "google_artifact_registry_repository" "backend_repo" {
  project       = var.project_id
  location      = var.region
  repository_id = "rag-backend-repo"
  format        = "DOCKER"
  description   = "RAG GCP Backend Docker images"

  depends_on = [google_project_service.apis]
}

# ─── Firestore Database ──────────────────────────────────────────────────────
resource "google_firestore_database" "default" {
  project     = var.project_id
  name        = "(default)"
  location_id = var.region == "us-central1" ? "nam5" : var.region
  type        = "FIRESTORE_NATIVE"

  depends_on = [google_project_service.apis]
}

# ─── Firestore Composite Indexes ─────────────────────────────────────────────

# conversations: user_id + updated_at (for listing conversations per user)
resource "google_firestore_index" "conversations_by_user" {
  project    = var.project_id
  database   = "(default)"
  collection = "conversations"

  fields {
    field_path = "user_id"
    order      = "ASCENDING"
  }
  fields {
    field_path = "updated_at"
    order      = "DESCENDING"
  }

  depends_on = [google_firestore_database.default]
}

# ─── Cloud Run Service Account ───────────────────────────────────────────────
resource "google_service_account" "backend_sa" {
  project      = var.project_id
  account_id   = "rag-backend-sa"
  display_name = "RAG Backend Cloud Run Service Account"
}

resource "google_project_iam_member" "backend_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.backend_sa.email}"
}

# ─── Cloud Run Service ───────────────────────────────────────────────────────
resource "google_cloud_run_v2_service" "backend" {
  project  = var.project_id
  name     = "rag-backend"
  location = var.region

  template {
    service_account = google_service_account.backend_sa.email

    scaling {
      min_instance_count = var.cloud_run_min_instances
      max_instance_count = var.cloud_run_max_instances
    }

    containers {
      image = var.backend_image

      resources {
        limits = {
          memory = var.cloud_run_memory
          cpu    = "1"
        }
      }

      # All environment variables injected here
      env { name = "GCP_PROJECT_ID";         value = var.project_id }
      env { name = "FIRESTORE_DATABASE_ID";  value = "(default)" }
      env { name = "ENVIRONMENT";            value = "production" }
      env { name = "GEMINI_MODEL";           value = var.gemini_model }
      env { name = "NVIDIA_NIM_API_BASE";    value = var.nvidia_nim_api_base }
      env { name = "NVIDIA_MODEL";           value = var.nvidia_model }
      env { name = "CORS_ORIGINS";           value = var.cors_origins }
      env { name = "ASSISTANT_SYSTEM_PROMPT"; value = var.assistant_system_prompt }

      # Sensitive values — in production use Secret Manager instead
      env { name = "GEMINI_API_KEY";        value = var.gemini_api_key }
      env { name = "NVIDIA_NIM_API_KEY";    value = var.nvidia_nim_api_key }
      env { name = "JWT_SECRET_KEY";        value = var.jwt_secret_key }

      startup_probe {
        http_get {
          path = "/api/health"
        }
        initial_delay_seconds = 10
        period_seconds        = 5
        failure_threshold     = 10
      }
    }

    timeout = "300s"
  }

  depends_on = [
    google_project_service.apis,
    google_firestore_database.default,
    google_artifact_registry_repository.backend_repo,
  ]
}

# ─── Cloud Run IAM — Public Access ───────────────────────────────────────────
resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.backend.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
```

---

## 6.5 `terraform/outputs.tf`

```hcl
output "cloud_run_url" {
  description = "The public URL of the Cloud Run backend service"
  value       = google_cloud_run_v2_service.backend.uri
}

output "artifact_registry_url" {
  description = "Artifact Registry docker repository URL"
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.backend_repo.repository_id}"
}

output "firestore_database" {
  description = "Firestore database name"
  value       = google_firestore_database.default.name
}

output "backend_service_account" {
  description = "Service account email used by Cloud Run"
  value       = google_service_account.backend_sa.email
}
```

---

## 6.6 Terraform Workflow

### Initialize

```bash
cd terraform/
terraform init
```

### Preview Changes

```bash
terraform plan -var-file="terraform.tfvars"
```

### Apply

```bash
terraform apply -var-file="terraform.tfvars"
```

Terraform will output:
```
cloud_run_url              = "https://rag-backend-xxxx-uc.a.run.app"
artifact_registry_url      = "us-central1-docker.pkg.dev/rag-gcp-xxx/rag-backend-repo"
firestore_database         = "(default)"
backend_service_account    = "rag-backend-sa@rag-gcp-xxx.iam.gserviceaccount.com"
```

### Destroy (when done learning)

```bash
terraform destroy -var-file="terraform.tfvars"
```

---

## 6.7 Upgrading to Secret Manager (Recommended for Production)

Instead of storing API keys as plain environment variable values, use
**Google Secret Manager** (free for up to 6 active secrets):

```hcl
# Create secrets
resource "google_secret_manager_secret" "gemini_api_key" {
  secret_id = "gemini-api-key"
  replication { auto {} }
}

resource "google_secret_manager_secret_version" "gemini_api_key" {
  secret      = google_secret_manager_secret.gemini_api_key.id
  secret_data = var.gemini_api_key
}

# Grant Cloud Run SA access to the secret
resource "google_secret_manager_secret_iam_member" "backend_gemini" {
  secret_id = google_secret_manager_secret.gemini_api_key.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.backend_sa.email}"
}

# Reference in Cloud Run container
env {
  name = "GEMINI_API_KEY"
  value_source {
    secret_key_ref {
      secret  = google_secret_manager_secret.gemini_api_key.secret_id
      version = "latest"
    }
  }
}
```

---

## 6.8 Phase 6 Checklist

- [ ] `terraform/` directory created
- [ ] `providers.tf` created (GCS backend points to Phase 1 bucket)
- [ ] `variables.tf` created with all required variables
- [ ] `main.tf` created (APIs, Artifact Registry, Firestore, indexes, Cloud Run, IAM)
- [ ] `outputs.tf` created
- [ ] `terraform.tfvars` created (not committed)
- [ ] `terraform.tfvars` added to `.gitignore`
- [ ] `terraform init` succeeds
- [ ] `terraform plan` shows expected resources with no errors
- [ ] `terraform apply` completes successfully
- [ ] Firestore indexes created (visible in GCP Console → Firestore → Indexes)
- [ ] Cloud Run service is accessible at the outputted URL
- [ ] `curl https://YOUR-URL.run.app/api/health` returns `{"status": "ok"}`

---

## Next Phase

➡️ [Phase 7 — CI/CD Pipeline with GitHub Actions](./phase-7-cicd.md)
