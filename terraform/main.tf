# ─── Enable Required GCP APIs ────────────────────────────────────────────────
resource "google_project_service" "services" {
  for_each = toset([
    "run.googleapis.com",
    "firestore.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudbuild.googleapis.com",
    "iam.googleapis.com",
    "firebase.googleapis.com",
    "firebasehosting.googleapis.com",
    "apikeys.googleapis.com"
  ])

  project            = var.project_id
  service            = each.key
  disable_on_destroy = false
}

# ─── Artifact Registry Docker Repository ─────────────────────────────────────
resource "google_artifact_registry_repository" "backend_repo" {
  project       = var.project_id
  location      = var.region
  repository_id = "rag-backend-repo"
  description   = "Atlas Chatbot Docker Repository"
  format        = "DOCKER"

  depends_on = [google_project_service.services]
}

# ─── Firestore Database (Native Mode) ────────────────────────────────────────
resource "google_firestore_database" "default" {
  project     = var.project_id
  name        = "(default)"
  location_id = var.region
  type        = "FIRESTORE_NATIVE"

  depends_on = [google_project_service.services]
}

# ─── Firestore Composite Index ───────────────────────────────────────────────
# conversations: user_id + updated_at (for listing user conversation history)
resource "google_firestore_index" "conversations_by_user" {
  project    = var.project_id
  database   = google_firestore_database.default.name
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

# ─── Cloud Run Service Account & IAM Permissions ─────────────────────────────
resource "google_service_account" "backend_sa" {
  project      = var.project_id
  account_id   = "rag-backend-sa"
  display_name = "Atlas Chatbot Backend Service Account"

  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "backend_firestore_user" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.backend_sa.email}"
}

# ─── Cloud Run v2 Service ─────────────────────────────────────────────────────
resource "google_cloud_run_v2_service" "backend" {
  project  = var.project_id
  name     = "rag-backend"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.backend_sa.email

    scaling {
      min_instance_count = 0
      max_instance_count = 3
    }

    containers {
      image = var.backend_image

      resources {
        limits = {
          cpu    = "1"
          memory = var.cloud_run_memory
        }
      }

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "FIRESTORE_DATABASE_ID"
        value = "(default)"
      }
      env {
        name  = "GEMINI_MODEL"
        value = "gemini/gemini-3.5-flash"
      }
      env {
        name  = "GEMINI_API_KEY"
        value = var.gemini_api_key
      }
      env {
        name  = "NVIDIA_NIM_API_KEY"
        value = var.nvidia_nim_api_key
      }
      env {
        name  = "JWT_SECRET_KEY"
        value = var.jwt_secret_key
      }
      env {
        name  = "ENVIRONMENT"
        value = "production"
      }
      env {
        name  = "CORS_ORIGINS"
        value = var.cors_origins
      }
    }
  }

  depends_on = [
    google_project_service.services,
    google_artifact_registry_repository.backend_repo,
    google_firestore_database.default
  ]
}

# ─── Make Cloud Run Publicly Accessible ──────────────────────────────────────
resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.backend.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# ─── Managed Restricted Firebase Web API Key ─────────────────────────────────
resource "google_apikeys_key" "firebase_web_key" {
  name         = "firebase-web-api-key"
  display_name = "Atlas Firebase Web Client Key"
  project      = var.project_id

  restrictions {
    browser_key_restrictions {
      allowed_referrers = [
        "http://localhost:5175",
        "http://localhost:5175/*",
        "http://127.0.0.1:5175",
        "http://127.0.0.1:5175/*",
        "https://${var.project_id}.web.app/*",
        "https://${var.project_id}.firebaseapp.com/*"
      ]
    }

    api_targets {
      service = "identitytoolkit.googleapis.com"
    }
    api_targets {
      service = "firestore.googleapis.com"
    }
  }

  depends_on = [google_project_service.services]
}

