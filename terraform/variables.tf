variable "project_id" {
  description = "GCP Project ID"
  type        = string
  default     = "ask-atlas-504009"
}

variable "region" {
  description = "GCP region for resources"
  type        = string
  default     = "us-central1"
}

variable "backend_image" {
  description = "Full Artifact Registry URI for backend container image"
  type        = string
  default     = "us-central1-docker.pkg.dev/ask-atlas-504009/rag-backend-repo/atlas-backend:latest"
}

variable "gemini_api_key" {
  description = "API key for Google Gemini API"
  type        = string
  sensitive   = true
  default     = ""
}

variable "nvidia_nim_api_key" {
  description = "API key for NVIDIA NIM API"
  type        = string
  sensitive   = true
  default     = ""
}

variable "jwt_secret_key" {
  description = "Secret key used for signing JWT tokens"
  type        = string
  sensitive   = true
  default     = "3aefbe8c3b4e72390f230f81d9f82d1e028b1e42f9b8c0e271a39dcf28bfec1d"
}

variable "cors_origins" {
  description = "Allowed CORS origins (comma-separated)"
  type        = string
  default     = "https://ask-atlas-504009.web.app,https://ask-atlas-504009.firebaseapp.com"
}

variable "cloud_run_memory" {
  description = "Memory allocated per Cloud Run instance"
  type        = string
  default     = "1Gi"
}

variable "cloud_sql_instance_name" {
  description = "Cloud SQL PostgreSQL instance name for document RAG"
  type        = string
  default     = "atlas-rag"
}

variable "cloud_sql_tier" {
  description = "Cloud SQL machine tier; this service has a baseline cost"
  type        = string
  default     = "db-f1-micro"
}

variable "cloud_sql_database_name" {
  description = "Database that stores document metadata and vectors"
  type        = string
  default     = "atlas_rag"
}

variable "cloud_sql_database_user" {
  description = "Application database user for document RAG"
  type        = string
  default     = "atlas_rag_app"
}

variable "cloud_sql_database_password" {
  description = "Password for the Cloud SQL application user"
  type        = string
  sensitive   = true
}