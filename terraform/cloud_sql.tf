resource "google_sql_database_instance" "rag" {
  project             = var.project_id
  name                = var.cloud_sql_instance_name
  region              = var.region
  database_version    = "POSTGRES_16"
  deletion_protection = true

  settings {
    tier              = var.cloud_sql_tier
    availability_type = "ZONAL"
    disk_autoresize   = true
    backup_configuration {
      enabled = true
    }
    ip_configuration {
      ipv4_enabled = true
    }
  }

  depends_on = [google_project_service.services]
}

resource "google_sql_database" "rag" {
  project  = var.project_id
  name     = var.cloud_sql_database_name
  instance = google_sql_database_instance.rag.name
}

resource "google_sql_user" "rag" {
  project  = var.project_id
  name     = var.cloud_sql_database_user
  instance = google_sql_database_instance.rag.name
  password = var.cloud_sql_database_password
}

resource "google_secret_manager_secret" "rag_database_password" {
  project   = var.project_id
  secret_id = "atlas-rag-database-password"
  replication {
    auto {}
  }

  depends_on = [google_project_service.services]
}

resource "google_secret_manager_secret_version" "rag_database_password" {
  secret      = google_secret_manager_secret.rag_database_password.id
  secret_data = var.cloud_sql_database_password
}

resource "google_project_iam_member" "backend_cloud_sql_client" {
  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.backend_sa.email}"
}

resource "google_secret_manager_secret_iam_member" "backend_rag_password" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.rag_database_password.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.backend_sa.email}"
}