# ðŸŒŸ Atlas AI Studio

Atlas AI is a premium, full-stack analytical assistant designed for document parsing, Exploratory Data Analysis (EDA), machine learning modeling, and coordinating specialist multi-agent workflows. 

It provides an intuitive chat workspace with Firebase-managed authentication, persistent conversation history, OCR document extraction, live web search, and interactive data-science dashboards.

---

## ðŸ—ºï¸ System Architecture

Our multi-agent system uses a React frontend split-pane workspace and a FastAPI Python backend orchestration layer deployed to GCP.

![Atlas AI system architecture](docs/assets/system_architecture.png)

```mermaid
flowchart LR
    User([User]) --> Hosting[Firebase Hosting<br/>React + Vite]
    Hosting --> Auth[Firebase Authentication<br/>Email/Password or Google]
    Hosting --> API[Cloud Run<br/>FastAPI Backend]
    Auth -->|Firebase ID token| API

    API --> Store[(Firestore<br/>Conversations + Memories)]
    API --> Intake[Document Intake<br/>PDF + DOCX + CSV/XLSX]
    Intake --> Extract[Text Extraction<br/>pypdf + DOCX XML]
    Extract --> OCR[Tesseract OCR<br/>Scanned PDFs]
    Extract --> RAG[Document-Grounded RAG<br/>Context Builder]
    OCR --> RAG
    RAG --> LLM[LiteLLM]
    API --> LLM
    LLM --> Vertex[Vertex AI<br/>Gemini 3.5 Flash<br/>Global endpoint]
    API --> Search[Web Search<br/>When enabled]
    API --> Executor[Data Analysis Executor<br/>EDA + Dashboards]
    Executor --> Store
    API -->|SSE streaming response| Hosting```

### ðŸ”„ Request Flow

1. **Serve & Auth**: Firebase Hosting serves the React UI. The user authenticates through Firebase Auth to receive a secure ID token.
2. **Gateway**: The frontend passes the Firebase ID token and prompt payload to the FastAPI gateway on Cloud Run.
3. **Persist & Parse**: The backend validates the credentials, writes the conversation turn to Firestore, and parses any uploaded document attachments.
4. **Model Call**: LiteLLM handles communication with GCP Vertex AI, defaulting to **Gemini 3.5 Flash**.
5. **Execution**: If a dataset is uploaded, the supervisor orchestrates specialist subagents to run sandbox-secured data profiling, visualization, and model training, generating real-time dashboards.
6. **SSE Stream**: The final response and active workspace payload are streamed back using Server-Sent Events (SSE).

---

## âœ¨ Features

- **Dynamic Split-Workspace**: Seamlessly switch between light and dark modes with compact/comfortable visual layouts.
- **Multi-Agent Orchestration**: Router evaluates complex developer requests to dispatch specialized subagents (Researcher, Coder, Critic) or sandbox execution pipelines.
- **Document-Grounded RAG**: Extract PDF/DOCX text, run OCR for scanned PDFs, and ground answers in the attached document context.
- **Robust Document Intake**: Extract text from digital PDFs, DOCX, CSVs, and Excel spreadsheets.
- **Docker Sandbox Execution**: Secured execution of dynamically generated Python scripts to profile and visualize datasets.
- **Intelligent Long-Term Memory**: Automatic background extraction and storage of durable user technical stack preferences and project goals.
- **Deep Web Search**: Real-time Google Search integration for up-to-date documentation and facts.
- **Tesseract OCR**: Document parsing capabilities for scanned or image-based PDF text extraction.

---

## ðŸ› ï¸ Technology Stack

| Component | Technology |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Marked (Markdown), Tailwind CSS |
| **Backend** | Python 3.13, FastAPI, Uvicorn, Pydantic v2 |
| **Authentication** | Firebase Authentication |
| **Database** | Google Cloud Firestore |
| **AI LLM Gateway** | LiteLLM connected to Google Vertex AI |
| **Sandbox Environment** | Isolated Docker containers |
| **Document Processing** | `pypdf`, Tesseract OCR, `poppler-utils` |
| **Infrastructure** | Docker Compose, Terraform, GCP Cloud Run |

---

## ðŸ“‚ Repository Structure

```text
rag_gcp/
â”œâ”€â”€ backend/       # FastAPI server, authentication, chat routing, memory, and agents
â”œâ”€â”€ frontend/      # React web application (Vite, TypeScript, Tailwind)
â”œâ”€â”€ terraform/     # Infrastructure as Code (IaC) configurations for GCP deployment
â”œâ”€â”€ executor/      # Sandbox data-science execution service
â”œâ”€â”€ scripts/       # Local environment orchestration and service management
â”œâ”€â”€ wikis/         # Internal documentation, architecture guidelines, and runbooks
â”œâ”€â”€ .env.example   # Backend configuration template
â”œâ”€â”€ Makefile       # Automation task commands
â””â”€â”€ README.md      # Project documentation
```

---

## âš¡ Getting Started

### ðŸ“‹ Prerequisites

Ensure you have the following installed locally:
* **NodeJS** `18+` and **pnpm** (Frontend package manager)
* **Python** `3.11+` and **uv** (Fast Python package installer)
* **Docker** & **Docker Compose**
* **Make** build utility
* **Google Cloud SDK** (`gcloud` CLI)

For OCR during local development, install Tesseract and Poppler:
```bash
# macOS (Homebrew)
brew install tesseract poppler

# Debian/Ubuntu (APT)
sudo apt-get install tesseract-ocr poppler-utils
```
> [!NOTE]
> The backend Docker container automatically configures and bundles these libraries during build.

---

### â˜ï¸ Google Cloud & Firebase Setup

1. **Authenticate and configure gcloud**:
   ```bash
   gcloud auth login
   gcloud auth application-default login
   gcloud config set project ask-atlas-504009
   ```

2. **Enable GCP APIs**:
   ```bash
   gcloud services enable \
     aiplatform.googleapis.com \
     firestore.googleapis.com \
     run.googleapis.com \
     artifactregistry.googleapis.com
   ```

3. **Enable Authentication in Firebase**:
   * Navigate to the Firebase Console.
   * Enable **Email/Password** and **Google** Sign-in providers.
   * Add `localhost` to the authorized OAuth domains list.
   * Copy the Web App configuration keys and populate them in `frontend/.env.development`.

Example frontend configuration file (`frontend/.env.development`):
```env
VITE_API_BASE_URL=http://localhost:8000
VITE_FIREBASE_API_KEY=your-firebase-web-api-key
VITE_FIREBASE_AUTH_DOMAIN=your-project.firebaseapp.com
VITE_FIREBASE_PROJECT_ID=your-project-id
VITE_FIREBASE_STORAGE_BUCKET=your-project.firebasestorage.app
VITE_FIREBASE_MESSAGING_SENDER_ID=your-sender-id
VITE_FIREBASE_APP_ID=your-app-id
```

---

### ðŸ’» Local Run Setup

1. Clone the repository and copy the backend configuration template:
   ```bash
   git clone <repository-url>
   cd rag_gcp
   cp .env.example .env
   ```

2. Edit `.env` to supply the GCP credentials and model settings:
   ```env
   GCP_PROJECT_ID=ask-atlas-504009
   GEMINI_MODEL=vertex_ai/gemini-3.5-flash
   VERTEXAI_PROJECT=ask-atlas-504009
   VERTEXAI_LOCATION=us-central1
   JWT_SECRET_KEY=replace-with-a-long-random-cryptographic-hash
   ```

3. Build and launch services using the automation `Makefile`:
   ```bash
   make setup  # Installs python virtual environments and npm packages
   make start  # Spins up Postgres, Redis, backend FastAPI, and Vite frontend
   ```

4. Once running, access the local endpoints:
   * **Frontend UI**: `http://localhost:5175`
   * **API Docs (Swagger)**: `http://localhost:8000/docs`
   * **Health Check**: `http://localhost:8000/health`

#### ðŸ› ï¸ Automation Commands
```bash
make ps       # View running container and local service statuses
make health   # Run connection check on backend and databases
make logs     # Tail application output logs
make stop     # Shut down local databases and FastAPI servers
make restart  # Re-launch the complete service bundle
```

---

## ðŸ’¾ Document Processing & OCR

The editor chat composer supports inline attachments.
* **Text files, PDFs, DOCX, CSVs, and spreadsheets** are parsed instantly upon upload.
* For **scanned or image-only documents**, you can explicitly prompt Atlas to run OCR:
  ```text
  Please run OCR on this scanned document and extract the tabular details.
  ```

---

## ðŸš€ Production Deployment

### ðŸŒ Frontend (Firebase Hosting)
```bash
cd frontend
pnpm build
firebase deploy --only hosting
```

### âš™ï¸ Backend (Cloud Run & Terraform)
Infrastructure definitions are defined inside `terraform/`. Configure credentials in `terraform.tfvars`:
```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform plan
terraform apply
```

> [!WARNING]
> Keep `.env`, `frontend/.env.development`, and `terraform/terraform.tfvars` private. They are excluded via `.gitignore` to prevent secret leaks.

---

## ðŸ” Troubleshooting

### âŒ Vertex AI returns `403 SERVICE_DISABLED`
The Vertex AI API is not active in your GCP project. Run the enable command:
```bash
gcloud services enable aiplatform.googleapis.com --project=your-gcp-project-id
```
Ensure that the executing principal or service account has the **Vertex AI User** role.

### âŒ Workspace starts without login screen
Refresh your browser with `Ctrl+Shift+R` to clear old cache. The dashboard is protected behind a Route Guard and requires authentication.

### âŒ Local port binding conflicts (5175 / 8000)
Verify no background service is occupying the ports, or run:
```bash
make stop
make start
```

---

## ðŸ”’ Pre-Commit Security Checklist

Always check for accidental credential staging before pushing changes:
```bash
git status --short
git diff --check
```

**Do not stage or push:**
- `.env` files
- `terraform.tfvars` files
- JSON private credential files (service account keys)
- `.pem`, `.key` private certificates

---

## ðŸ“„ License

This software is distributed under the **MIT License**. Check `LICENSE` for the full legal text.

