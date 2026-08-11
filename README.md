# 🌌 Atlas AI — Enterprise Cloud RAG & Chatbot Platform

[![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)
[![GCP Cloud Run](https://img.shields.io/badge/GCP-Cloud_Run-4285F4?logo=googlecloud&logoColor=white)](https://cloud.google.com/run)
[![Firebase Hosting](https://img.shields.io/badge/Firebase-Hosting-FFCA28?logo=firebase&logoColor=black)](https://firebase.google.com/docs/hosting)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19.1-61DAFB?logo=react&logoColor=black)](https://react.dev)
[![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?logo=terraform&logoColor=white)](https://www.terraform.io)

**Atlas AI** is a production-ready, high-scale conversational AI platform built with a modern **React 19 + Vite** frontend, a high-throughput **FastAPI** streaming backend, **GCP Cloud Run**, **Google Firestore**, and multi-model AI routing via **LiteLLM**, **Google Gemini 2.5 Flash**, and **NVIDIA NIM**.

---

## 📐 System Architecture

![Atlas AI System Architecture](docs/assets/system_architecture.png)

---

## ⚡ End-to-End System Workflow

The diagram below illustrates how user requests flow from the React frontend, through JWT authentication and Server-Sent Events (SSE) streaming, to AI model inference and Firestore persistence.

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 End User
    participant Frontend as ⚛️ React 19 Frontend (Firebase)
    participant Auth as 🔐 Auth Service (JWT / Firebase)
    participant API as 🚀 FastAPI Backend (Cloud Run)
    participant LLM as 🧠 LiteLLM Router (Gemini / NVIDIA)
    participant DB as ⚡ Google Firestore DB

    User->>Frontend: Input Chat Message / Image
    Frontend->>Auth: Validate JWT Session Token
    Auth-->>Frontend: Token Active & Authorized
    Frontend->>API: POST /api/chat/stream (SSE Request)
    API->>DB: Fetch & Append User Message
    API->>LLM: Stream Prompt to Model (Gemini / NVIDIA NIM)
    loop Token Streaming
        LLM-->>API: Yield Partial Token Delta
        API-->>Frontend: Server-Sent Event (SSE Chunk)
        Frontend-->>User: Render Smooth Streaming Text
    end
    API->>DB: Persist Final Assistant Response & Update Meta
```

---

## ✨ Key Features

- **🎨 Modern Glassmorphic UI**: Ambient mesh neon lighting, deep slate color system, custom dark scrollbars, and fluid animations.
- **⚡ Real-time SSE Streaming**: Ultra-low latency token streaming over Server-Sent Events for instant conversational feedback.
- **🧠 Multi-Model AI Routing**: Powered by LiteLLM with support for **Google Gemini 2.5 Flash** and **NVIDIA NIM** model acceleration.
- **💾 Session & History Persistence**: Serverless storage with **Google Firestore** in Native Mode, featuring automated conversation indexing.
- **🖼️ Multimodal Support**: Drag-and-drop or file selector image attachments with responsive lightbox modal view.
- **📋 Interactive Code Blocks**: Formatted syntax blocks with a one-click **"Copy Code"** button.
- **📱 Fully Responsive**: Built-in mobile navigation drawer for seamless experience on smartphones and tablets.
- **🏗️ Infrastructure as Code (IaC)**: Automated deployment scripts and Terraform manifests for GCP APIs, Cloud Run, Firestore, and Artifact Registry.

---

## 🛠️ Technology Stack

| Layer | Technologies & Tools |
| :--- | :--- |
| **Frontend UI** | React 19, TypeScript, Vite, Glassmorphic CSS Design System, Marked.js |
| **Frontend Hosting** | Firebase Hosting |
| **Backend API** | Python 3.11, FastAPI, Uvicorn, SSE (Server-Sent Events), Pydantic v2 |
| **Backend Hosting** | GCP Cloud Run (v2 Containerized Service) |
| **AI / LLM Orchestration** | LiteLLM, Google Gemini 2.5 Flash, NVIDIA NIM API |
| **Database & Auth** | Google Cloud Firestore (Native Mode), JWT Authentication, PyJWT, Passlib |
| **Infrastructure & DevOps** | Terraform, Docker, Docker Compose, Artifact Registry |

---

## 📁 Repository Structure

```text
rag_gcp/
├── backend/                  # FastAPI Python Application
│   ├── app/
│   │   ├── api/              # API Route Handlers (chat, auth, health)
│   │   ├── core/             # App Config & JWT Security Settings
│   │   ├── schemas/          # Pydantic Data Models & Validation
│   │   └── services/         # Assistant Service & Firestore Session Store
│   ├── Dockerfile            # Production Multi-Stage Container Definition
│   └── pyproject.toml        # Python Dependencies & Package Specs
│
├── frontend/                 # React 19 + Vite Frontend Application
│   ├── src/
│   │   ├── components/       # Login & Auth Components
│   │   ├── lib/              # API Client & Firebase Auth Providers
│   │   ├── App.tsx           # Main Chat Interface & Interactive Chips
│   │   └── styles.css        # Glassmorphism Design System & Animations
│   ├── firebase.json         # Firebase Hosting Deployment Configuration
│   └── package.json          # Node Dependencies & Build Scripts
│
├── terraform/                # Infrastructure as Code (GCP Provisioning)
│   ├── main.tf               # Cloud Run, Firestore, Artifact Registry & IAM
│   ├── variables.tf          # Configurable Variables
│   └── outputs.tf            # Service URLs & Deployment Outputs
│
├── docs/                     # Documentation Assets & System Diagrams
│   └── assets/
│       └── system_architecture.png
│
├── docker-compose.yml        # Local Development Supporting Stack
├── Makefile                  # Utility Commands (start, stop, setup, logs)
└── README.md                 # System Overview & Developer Guide
```

---

## 🚀 Quick Start & Local Setup

### Prerequisites

Ensure you have the following installed on your system:
- **Node.js** v18+ and **pnpm** (or `npm`)
- **Python** 3.11+
- **Docker** & **Docker Compose**
- **Make** (optional, for convenient shortcut execution)

### 1. Clone & Configure Environment

```bash
git clone https://github.com/your-username/rag_gcp.git
cd rag_gcp

# Copy environment templates
cp .env.example .env
cp frontend/.env.production frontend/.env
```

Edit `.env` and fill in your credentials:
```env
GCP_PROJECT_ID=your-gcp-project-id
GEMINI_API_KEY=your-gemini-api-key
NVIDIA_NIM_API_KEY=your-nvidia-api-key
JWT_SECRET_KEY=your-random-32-character-secret
```

### 2. Local Setup using Makefile

```bash
# Setup backend virtual environment and frontend node_modules
make setup

# Start backing services (Postgres, Redis, Qdrant, MinIO) + Backend & Frontend
make start
```

Your applications will be running at:
- **Frontend App**: `http://localhost:5175` (or `http://localhost:5173`)
- **FastAPI OpenAPI Docs**: `http://localhost:8000/docs`
- **Backend Health Check**: `http://localhost:8000/health`

To view service logs or stop services:
```bash
make logs-backend
make stop
```

---

## ☁️ Production Deployment Guide

### Deploying Frontend to Firebase Hosting

1. Build the production React static bundle:
   ```bash
   cd frontend
   npm run build
   ```

2. Deploy to Firebase:
   ```bash
   npx firebase-tools deploy --only hosting
   ```

---

### Provisioning GCP Infrastructure with Terraform

1. Change directory to `terraform`:
   ```bash
   cd terraform
   cp terraform.tfvars.example terraform.tfvars
   ```

2. Initialize and Apply Terraform Plan:
   ```bash
   terraform init
   terraform plan
   terraform apply
   ```

Terraform automatically provisions:
- GCP Artifact Registry Repository (`rag-backend-repo`)
- Firestore Native Database & Composite Indexes (`user_id` + `updated_at`)
- Cloud Run Service Account & Datastore IAM Roles
- Publicly accessible Cloud Run Backend Service with environment secrets

---

## ⚙️ Environment Variables Reference

| Key | Description | Default / Example |
| :--- | :--- | :--- |
| `GCP_PROJECT_ID` | GCP Project ID for Firestore & Cloud Run | `my-gcp-project` |
| `GEMINI_API_KEY` | Google AI Studio API Key for Gemini models | `your-gemini-api-key` |
| `NVIDIA_NIM_API_KEY` | NVIDIA NIM Microservices API Key | `nvapi-...` |
| `GEMINI_MODEL` | Default LiteLLM Target Model | `gemini/gemini-3.5-flash` |
| `JWT_SECRET_KEY` | Secret key used for signing JWT tokens | `super-secret-key-32-chars` |
| `CORS_ORIGINS` | Allowed CORS origins for FastAPI backend | `http://localhost:5175,https://*.web.app` |

---

## 📜 License

Distributed under the MIT License. See `LICENSE` for more information.
