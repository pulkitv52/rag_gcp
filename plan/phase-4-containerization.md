# Phase 4 — Containerization & Cloud Run Deployment

**Objective**: Package the FastAPI backend into a production-ready Docker container,
push it to GCP Artifact Registry, and deploy it on Cloud Run with scale-to-zero,
all secrets injected via environment variables.

---

## 4.1 Production Dockerfile

Create `backend/Dockerfile` (multi-stage build for minimal image size):

```dockerfile
# ─── Stage 1: Build dependencies ─────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build tools needed for C extensions (e.g. bcrypt)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Install pip
RUN pip install --upgrade pip

COPY pyproject.toml .
RUN pip install --no-cache-dir --prefix=/install ".[standard]" || \
    pip install --no-cache-dir --prefix=/install .

# ─── Stage 2: Runtime ────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY app/ ./app/

# Cloud Run injects $PORT at runtime; default to 8000 for local Docker testing
ENV PORT=8000

# Run as non-root user
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser
USER appuser

# Uvicorn listens on the dynamic $PORT injected by Cloud Run
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
```

> [!TIP]
> **Lightweight Footprint**: Without heavy RAG ML dependencies or vector libraries, the backend container starts in < 2 seconds and operates comfortably within **512 MiB to 1 GiB** of memory.

---

## 4.2 `.dockerignore`

Create `backend/.dockerignore` to keep the image small:

```
.venv/
__pycache__/
*.pyc
*.pyo
*.pyd
.pytest_cache/
tests/
*.egg-info/
.git/
.env
*.env
```

---

## 4.3 Local Container Test

Before pushing to GCP, verify the container runs locally:

```bash
# Build
docker build -t rag-backend:local ./backend

# Run (using your local .env file for secrets)
docker run --rm -p 8000:8000 \
  --env-file .env \
  -e GOOGLE_APPLICATION_CREDENTIALS=/app/credentials.json \
  -v $(pwd)/terraform-sa-key.json:/app/credentials.json:ro \
  rag-backend:local

# Test health endpoint
curl http://localhost:8000/api/health
```

---

## 4.4 Push Image to Artifact Registry

### 4.4.1 Create Repository (Terraform does this automatically in Phase 6; use this for manual setup)

```bash
gcloud artifacts repositories create rag-backend-repo \
  --repository-format=docker \
  --location=us-central1 \
  --description="RAG GCP Backend container images"
```

### 4.4.2 Authenticate Docker to Artifact Registry

```bash
gcloud auth configure-docker us-central1-docker.pkg.dev
```

### 4.4.3 Build and Push

```bash
PROJECT_ID=$(gcloud config get-value project)
IMAGE=us-central1-docker.pkg.dev/$PROJECT_ID/rag-backend-repo/rag-backend

# Build
docker build -t $IMAGE:latest ./backend

# Push
docker push $IMAGE:latest
```

---

## 4.5 Deploy to Cloud Run

### 4.5.1 Manual Deploy Command

```bash
PROJECT_ID=$(gcloud config get-value project)
IMAGE=us-central1-docker.pkg.dev/$PROJECT_ID/rag-backend-repo/rag-backend:latest

gcloud run deploy rag-backend \
  --image=$IMAGE \
  --platform=managed \
  --region=us-central1 \
  --allow-unauthenticated \
  --memory=1Gi \
  --cpu=1 \
  --min-instances=0 \
  --max-instances=3 \
  --concurrency=80 \
  --timeout=300 \
  --set-env-vars="GCP_PROJECT_ID=${PROJECT_ID}" \
  --set-env-vars="FIRESTORE_DATABASE_ID=(default)" \
  --set-env-vars="GEMINI_API_KEY=your-key-here" \
  --set-env-vars="NVIDIA_NIM_API_KEY=your-key-here" \
  --set-env-vars="NVIDIA_NIM_API_BASE=https://integrate.api.nvidia.com/v1" \
  --set-env-vars="GEMINI_MODEL=gemini/gemini-3.5-flash" \
  --set-env-vars="JWT_SECRET_KEY=your-strong-secret-here" \
  --set-env-vars="ENVIRONMENT=production" \
  --set-env-vars="CORS_ORIGINS=https://your-firebase-app.web.app,https://your-custom-domain.com"
```

> [!NOTE]
> In Phase 6 (Terraform), all environment variables are injected declaratively via
> `google_cloud_run_v2_service` resource — no manual `gcloud run deploy` needed.

### 4.5.2 Get the Cloud Run URL

```bash
gcloud run services describe rag-backend \
  --region=us-central1 \
  --format="value(status.url)"
```

This URL is used as `VITE_API_BASE_URL` in Phase 5.

---

## 4.6 Cloud Run Configuration Explained

| Parameter | Value | Reason |
|-----------|-------|--------|
| `--memory=1Gi` | 1 GiB | Fast async conversational API execution |
| `--cpu=1` | 1 vCPU | Adequate for async FastAPI workloads |
| `--min-instances=0` | 0 | **Scale to zero** when idle → $0 cost |
| `--max-instances=3` | 3 | Cap cost at 3 concurrent containers max |
| `--concurrency=80` | 80 | FastAPI is async; handles 80 concurrent requests per instance |
| `--timeout=60` | 60s | Fast response streaming |
| `--allow-unauthenticated` | true | Public API; JWT-based auth handled in the app |

---

## 4.7 Workload Identity (Recommended for Production)

Instead of mounting a service account key JSON, use **Workload Identity** to grant
the Cloud Run service account direct access to Firestore:

```bash
# Create a dedicated Cloud Run service account
gcloud iam service-accounts create rag-backend-sa \
  --display-name="RAG Backend Cloud Run SA"

# Grant Firestore access
PROJECT_ID=$(gcloud config get-value project)
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:rag-backend-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/datastore.user"

# Deploy using the service account (instead of a key file)
gcloud run deploy rag-backend \
  --service-account="rag-backend-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  ... (other flags)
```

With Workload Identity, the Firestore Python SDK will automatically authenticate
using the Cloud Run service account — no `GOOGLE_APPLICATION_CREDENTIALS` needed
in the container environment.

---

## 4.8 Health Check Endpoint

Ensure `backend/app/api/routes/health.py` is responding. Cloud Run uses this
for startup and readiness probes:

```python
from fastapi import APIRouter

router = APIRouter()

@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}
```

---

## 4.9 Phase 4 Checklist

- [ ] `backend/Dockerfile` created (multi-stage build)
- [ ] `backend/.dockerignore` created
- [ ] Local Docker build succeeds: `docker build -t rag-backend:local ./backend`
- [ ] Local Docker run passes health check: `curl http://localhost:8000/api/health`
- [ ] Artifact Registry repository created (manually or via Terraform)
- [ ] Docker image pushed to Artifact Registry
- [ ] Cloud Run service deployed
- [ ] Cloud Run URL accessible and returns `{"status": "ok"}`
- [ ] Cloud Run service account created with Firestore `roles/datastore.user`
- [ ] API tested end-to-end (register → login → chat)

---

## Next Phase

➡️ [Phase 5 — Frontend Hosting on Firebase](./phase-5-frontend-hosting.md)
