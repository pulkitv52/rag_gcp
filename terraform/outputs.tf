output "cloud_run_url" {
  description = "Public HTTPS endpoint URL of deployed Cloud Run backend"
  value       = google_cloud_run_v2_service.backend.uri
}

output "artifact_registry_repository" {
  description = "Artifact Registry Docker repository ID"
  value       = google_artifact_registry_repository.backend_repo.id
}

output "firestore_database_name" {
  description = "Firestore database resource name"
  value       = google_firestore_database.default.name
}

output "service_account_email" {
  description = "Service Account email used by Cloud Run service"
  value       = google_service_account.backend_sa.email
}

output "firebase_api_key" {
  description = "Managed & restricted Firebase Web Client API key"
  value       = google_apikeys_key.firebase_web_key.key_string
  sensitive   = true
}

