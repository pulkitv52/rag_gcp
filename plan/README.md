# GCP Serverless Migration Plan — Atlas Chatbot

> **Goal**: Migrate the local Docker Compose Atlas Chatbot (FastAPI + React Vite) to a fully serverless,
> scale-to-zero GCP architecture costing near $0 on the Free Tier.

---

## Architecture Summary

```
[User Browser]
      │
      ▼
Firebase Hosting (Vite SPA – static assets, global CDN)
      │
      ▼ HTTPS API calls
Cloud Run (FastAPI container – scale-to-zero)
      │
      ├─► Firestore (users · conversations history)
      └─► LiteLLM ──► Gemini 2.5 Flash / NVIDIA gpt-oss-20b (LLM)
```

**Local Services Replaced/Removed**: PostgreSQL → Firestore · Redis → Serverless Async State

---

## Phase Index

| Phase | File | Focus |
|-------|------|-------|
| 1 | [phase-1-gcp-foundation.md](./phase-1-gcp-foundation.md) | GCP project setup, IAM, Terraform bootstrap |
| 2 | [phase-2-firestore-migration.md](./phase-2-firestore-migration.md) | Backend code refactor: Postgres → Firestore NoSQL (`users`, `conversations`) |
| 3 | [phase-3-vector-migration.md](./phase-3-vector-migration.md) | *(Omitted — RAG & Vector Search Not Required)* |
| 4 | [phase-4-containerization.md](./phase-4-containerization.md) | Dockerfile, Cloud Run deployment |
| 5 | [phase-5-frontend-hosting.md](./phase-5-frontend-hosting.md) | Vite build + Firebase Hosting deployment |
| 6 | [phase-6-terraform-iac.md](./phase-6-terraform-iac.md) | Full IaC with Terraform (all GCP resources) |
| 7 | [manual-deployment-guide.md](./manual-deployment-guide.md) | Manual Deployment Guide (Cloud Shell / CLI) |

---

## Prerequisites

- GCP account with billing enabled (Free Tier applies)
- `gcloud` CLI installed and authenticated
- `terraform` >= 1.7 installed
- Docker installed locally
- Node.js >= 20 and `npm`/`pnpm` installed (for frontend build)
- Python >= 3.11 (for local backend testing)

---

## Cost Estimate (Free Tier)

| Service | Free Tier Limit | Expected Cost |
|---------|----------------|---------------|
| Cloud Run | 2M req/mo · 360k GB-sec/mo · 180k vCPU-sec/mo | **$0** |
| Firestore | 1 GiB storage · 50k reads/day · 20k writes/day | **$0** |
| Firebase Hosting | 10 GiB storage · 360 MB/day transfer | **$0** |
| Artifact Registry | First 0.5 GiB/month free | **~$0** |
| Cloud Build | 120 build-minutes/day free | **$0** |
| NVIDIA NIM API | Free tier credits | **$0** |
| Gemini API | Free tier (60 req/min) | **$0** |
