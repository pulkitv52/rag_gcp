# Phase 7 — CI/CD Pipeline with GitHub Actions

**Objective**: Automate the full build-and-deploy cycle using GitHub Actions so that
every merge to `main` automatically builds the Docker image, pushes it to Artifact Registry,
deploys the backend to Cloud Run, builds the Vite bundle, and deploys the frontend to
Firebase Hosting — all without manual steps.

---

## 7.1 Overview of the CI/CD Pipeline

```
GitHub PR opened
       │
       ▼
[CI] Run tests + lint (on every PR)
       │
       ▼
PR merged to main
       │
       ▼
[CD Backend]
  1. docker build ./backend
  2. docker push → Artifact Registry
  3. gcloud run deploy rag-backend

[CD Frontend]  (parallel)
  1. pnpm install + pnpm build
  2. firebase deploy --only hosting
```

---

## 7.2 Required GitHub Secrets

Set these in **GitHub → Settings → Secrets and Variables → Actions**:

| Secret Name | Value |
|-------------|-------|
| `GCP_PROJECT_ID` | Your GCP project ID |
| `GCP_SA_KEY` | Base64-encoded Terraform service account JSON key |
| `FIREBASE_SERVICE_ACCOUNT` | Firebase service account JSON (for `firebase deploy`) |
| `GEMINI_API_KEY` | Gemini API key |
| `NVIDIA_NIM_API_KEY` | NVIDIA NIM API key |
| `JWT_SECRET_KEY` | JWT signing secret |
| `CORS_ORIGINS` | Firebase Hosting URL |

### Generate `GCP_SA_KEY`

```bash
# Encode the service account key as base64
base64 -w 0 terraform-sa-key.json
```

Paste the output as the `GCP_SA_KEY` secret value.

### Generate `FIREBASE_SERVICE_ACCOUNT`

```bash
# Create a Firebase-specific service account
PROJECT_ID=$(gcloud config get-value project)

gcloud iam service-accounts create firebase-ci-sa \
  --display-name="Firebase CI Service Account"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:firebase-ci-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/firebasehosting.admin"

gcloud iam service-accounts keys create firebase-ci-sa-key.json \
  --iam-account="firebase-ci-sa@${PROJECT_ID}.iam.gserviceaccount.com"

# Paste the JSON content directly into the GitHub secret
cat firebase-ci-sa-key.json
```

---

## 7.3 CI Workflow — Tests & Lint

### `.github/workflows/ci.yml`

```yaml
name: CI — Tests & Lint

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]

jobs:
  backend-tests:
    name: Backend Tests
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: backend

    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: pip

      - name: Install dependencies
        run: pip install -e ".[dev]"

      - name: Run pytest
        run: pytest tests/ -v --tb=short
        env:
          GCP_PROJECT_ID: "test-project"
          FIRESTORE_DATABASE_ID: "(default)"
          GEMINI_API_KEY: "fake-key"
          NVIDIA_NIM_API_KEY: "fake-key"
          JWT_SECRET_KEY: "test-secret-key"

  frontend-typecheck:
    name: Frontend Typecheck
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: frontend

    steps:
      - uses: actions/checkout@v4

      - name: Set up Node.js
        uses: actions/setup-node@v4
        with:
          node-version: "20"

      - name: Install pnpm
        uses: pnpm/action-setup@v3
        with:
          version: 9

      - name: Install dependencies
        run: pnpm install --frozen-lockfile

      - name: Typecheck
        run: pnpm typecheck
```

---

## 7.4 Backend Deployment Workflow

### `.github/workflows/deploy-backend.yml`

```yaml
name: Deploy — Backend to Cloud Run

on:
  push:
    branches: [main]
    paths:
      - "backend/**"
      - ".github/workflows/deploy-backend.yml"

env:
  REGION: us-central1
  REPO: rag-backend-repo
  SERVICE: rag-backend

jobs:
  deploy-backend:
    name: Build & Deploy Backend
    runs-on: ubuntu-latest

    permissions:
      contents: read
      id-token: write   # Required for Workload Identity Federation (optional)

    steps:
      - uses: actions/checkout@v4

      - name: Authenticate to GCP
        uses: google-github-actions/auth@v2
        with:
          credentials_json: ${{ secrets.GCP_SA_KEY }}

      - name: Set up Cloud SDK
        uses: google-github-actions/setup-gcloud@v2

      - name: Configure Docker for Artifact Registry
        run: gcloud auth configure-docker ${{ env.REGION }}-docker.pkg.dev --quiet

      - name: Build and Push Docker Image
        run: |
          IMAGE="${{ env.REGION }}-docker.pkg.dev/${{ secrets.GCP_PROJECT_ID }}/${{ env.REPO }}/${{ env.SERVICE }}"
          COMMIT_SHA="${{ github.sha }}"

          docker build -t "${IMAGE}:${COMMIT_SHA}" -t "${IMAGE}:latest" ./backend

          docker push "${IMAGE}:${COMMIT_SHA}"
          docker push "${IMAGE}:latest"

          echo "IMAGE_URL=${IMAGE}:${COMMIT_SHA}" >> $GITHUB_ENV

      - name: Deploy to Cloud Run
        run: |
          gcloud run deploy ${{ env.SERVICE }} \
            --image="${{ env.IMAGE_URL }}" \
            --region="${{ env.REGION }}" \
            --platform=managed \
            --quiet \
            --update-env-vars="GEMINI_API_KEY=${{ secrets.GEMINI_API_KEY }},NVIDIA_NIM_API_KEY=${{ secrets.NVIDIA_NIM_API_KEY }},JWT_SECRET_KEY=${{ secrets.JWT_SECRET_KEY }},CORS_ORIGINS=${{ secrets.CORS_ORIGINS }}"

      - name: Print Cloud Run URL
        run: |
          gcloud run services describe ${{ env.SERVICE }} \
            --region="${{ env.REGION }}" \
            --format="value(status.url)"
```

---

## 7.5 Frontend Deployment Workflow

### `.github/workflows/deploy-frontend.yml`

```yaml
name: Deploy — Frontend to Firebase Hosting

on:
  push:
    branches: [main]
    paths:
      - "frontend/**"
      - ".github/workflows/deploy-frontend.yml"

jobs:
  deploy-frontend:
    name: Build & Deploy Frontend
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: frontend

    steps:
      - uses: actions/checkout@v4

      - name: Set up Node.js
        uses: actions/setup-node@v4
        with:
          node-version: "20"

      - name: Install pnpm
        uses: pnpm/action-setup@v3
        with:
          version: 9

      - name: Install dependencies
        run: pnpm install --frozen-lockfile

      - name: Build production bundle
        run: pnpm run build
        env:
          VITE_API_BASE_URL: ${{ secrets.CLOUD_RUN_URL }}

      - name: Deploy to Firebase Hosting
        uses: FirebaseExtended/action-hosting-deploy@v0
        with:
          repoToken: ${{ secrets.GITHUB_TOKEN }}
          firebaseServiceAccount: ${{ secrets.FIREBASE_SERVICE_ACCOUNT }}
          channelId: live
          projectId: ${{ secrets.GCP_PROJECT_ID }}
          entryPoint: frontend
```

> [!NOTE]
> `FirebaseExtended/action-hosting-deploy` uses the official Firebase GitHub Action.
> It expects `firebase.json` and `.firebaserc` to exist in the `entryPoint` directory.

---

## 7.6 Terraform Plan on PR (Optional but Recommended)

### `.github/workflows/terraform-plan.yml`

```yaml
name: Terraform — Plan on PR

on:
  pull_request:
    paths:
      - "terraform/**"

jobs:
  terraform-plan:
    name: Terraform Plan
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: terraform

    steps:
      - uses: actions/checkout@v4

      - name: Setup Terraform
        uses: hashicorp/setup-terraform@v3
        with:
          terraform_version: "1.9"

      - name: Authenticate to GCP
        uses: google-github-actions/auth@v2
        with:
          credentials_json: ${{ secrets.GCP_SA_KEY }}

      - name: Terraform Init
        run: terraform init

      - name: Terraform Plan
        run: |
          terraform plan \
            -var="project_id=${{ secrets.GCP_PROJECT_ID }}" \
            -var="gemini_api_key=${{ secrets.GEMINI_API_KEY }}" \
            -var="nvidia_nim_api_key=${{ secrets.NVIDIA_NIM_API_KEY }}" \
            -var="jwt_secret_key=${{ secrets.JWT_SECRET_KEY }}" \
            -var="backend_image=placeholder:latest" \
            -no-color 2>&1 | tee plan.txt

      - name: Post Plan to PR
        uses: actions/github-script@v7
        with:
          script: |
            const fs = require('fs');
            const plan = fs.readFileSync('terraform/plan.txt', 'utf8');
            github.rest.issues.createComment({
              issue_number: context.issue.number,
              owner: context.repo.owner,
              repo: context.repo.repo,
              body: '## Terraform Plan\n```\n' + plan.slice(0, 65000) + '\n```'
            });
```

---

## 7.7 Branch Protection Rules (Recommended)

In GitHub → Settings → Branches → Add rule for `main`:

- ✅ Require status checks to pass before merging
  - Required checks: `Backend Tests`, `Frontend Typecheck`
- ✅ Require pull request reviews before merging (optional for solo dev)
- ✅ Do not allow bypassing the above settings

---

## 7.8 Deployment Summary Diagram

```
┌──────────────────────────────────────────────────────────┐
│                      GitHub Push to main                  │
└──────────────┬───────────────────────┬───────────────────┘
               │                       │
               ▼                       ▼
   ┌──────────────────┐    ┌──────────────────────────┐
   │  deploy-backend  │    │    deploy-frontend       │
   │                  │    │                          │
   │ docker build     │    │ pnpm install             │
   │ docker push      │    │ pnpm run build           │
   │ gcloud run deploy│    │ firebase deploy          │
   └──────────┬───────┘    └───────────┬──────────────┘
              │                        │
              ▼                        ▼
   ┌──────────────────┐    ┌──────────────────────────┐
   │   Cloud Run      │    │   Firebase Hosting        │
   │  (new revision)  │    │   (updated CDN cache)     │
   └──────────────────┘    └──────────────────────────┘
```

---

## 7.9 Phase 7 Checklist

- [ ] `.github/workflows/` directory created
- [ ] `ci.yml` created (tests + typecheck on every PR)
- [ ] `deploy-backend.yml` created (build + push + Cloud Run deploy on `main`)
- [ ] `deploy-frontend.yml` created (build + Firebase deploy on `main`)
- [ ] `terraform-plan.yml` created (plan output on Terraform PRs)
- [ ] All required GitHub secrets set (see Section 7.2 table)
- [ ] CI workflow passes on a test PR
- [ ] Backend deployment workflow triggers and deploys a new Cloud Run revision
- [ ] Frontend deployment workflow triggers and updates Firebase Hosting
- [ ] Branch protection rules configured on `main`

---

## Migration Complete! ✅

You now have a **fully serverless, scale-to-zero, $0-cost** GCP deployment with:

| Component | Technology |
|-----------|-----------|
| Frontend | Firebase Hosting (global CDN) |
| Backend API | Cloud Run (scale-to-zero FastAPI) |
| Database | Firestore (NoSQL + vector search) |
| Container Registry | Artifact Registry |
| Infrastructure | Terraform (declarative IaC) |
| CI/CD | GitHub Actions |

### Back to Index

⬅️ [README.md](./README.md)
