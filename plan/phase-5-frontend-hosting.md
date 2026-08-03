# Phase 5 — Frontend Hosting on Firebase

**Objective**: Build the Vite + React SPA for production, configure Firebase Hosting,
and deploy it to Google's global CDN with HTTPS, all for free.

---

## 5.1 Why Firebase Hosting (Not GCS + Load Balancer)

| Option | Cost | HTTPS | Custom Domain | CDN |
|--------|------|-------|---------------|-----|
| GCS static website | Free storage, but **$20/mo LB** needed for HTTPS | ❌ (manual) | ❌ (manual) | Limited |
| **Firebase Hosting** | **100% Free** | ✅ (auto) | ✅ (free SSL) | ✅ (global) |

Firebase Hosting gives you:
- Automatic SSL/TLS certificates via Let's Encrypt
- Global CDN with edge caching
- Custom domain support
- One-command deploys

---

## 5.2 Frontend Environment Configuration

### `frontend/.env.production`

Create this file for the production Vite build:

```env
VITE_API_BASE_URL=https://YOUR-CLOUD-RUN-URL.run.app
VITE_ALLOWED_HOSTS=your-firebase-app.web.app,your-custom-domain.com
```

Replace `YOUR-CLOUD-RUN-URL` with the URL from Phase 4 step 4.5.2.

> [!IMPORTANT]
> Vite only bundles environment variables prefixed with `VITE_` into the
> static build. Never put secrets (API keys, JWT secrets) in frontend `.env` files.

### `frontend/.env.development` (existing `.env` is fine for local dev)

```env
VITE_API_BASE_URL=http://localhost:8000
```

---

## 5.3 Vite Build Configuration

Verify `frontend/vite.config.js` is ready for production:

```js
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    sourcemap: false,    // Disable source maps in production
    minify: 'esbuild',  // Fast minification
  },
  server: {
    port: 5175,
  }
})
```

---

## 5.4 Install Firebase CLI

```bash
# Install globally (run once)
npm install -g firebase-tools

# Verify
firebase --version
```

---

## 5.5 Firebase Project Setup

### 5.5.1 Login

```bash
firebase login
```

### 5.5.2 Add Firebase to Your GCP Project

Firebase is built on top of GCP — your existing GCP project can be used directly:

```bash
# List available projects
firebase projects:list

# Use your existing GCP project
firebase use rag-gcp-YOUR-SUFFIX
```

If the project isn't listed, add Firebase to it via the Firebase console:
https://console.firebase.google.com → "Add project" → "Use existing GCP project"

---

## 5.6 Initialize Firebase Hosting

Run this from the `frontend/` directory:

```bash
cd frontend/
firebase init hosting
```

You will be prompted:
- **Project**: Select your GCP project
- **Public directory**: `dist`
- **Configure as single-page app (rewrite all URLs to /index.html)**: **Yes**
- **Set up automatic builds with GitHub Actions**: **No** (handled in Phase 7)
- **Overwrite dist/index.html**: **No**

This creates two files:
- `frontend/firebase.json`
- `frontend/.firebaserc`

### Expected `firebase.json`

```json
{
  "hosting": {
    "public": "dist",
    "ignore": [
      "firebase.json",
      "**/.*",
      "**/node_modules/**"
    ],
    "rewrites": [
      {
        "source": "**",
        "destination": "/index.html"
      }
    ],
    "headers": [
      {
        "source": "**/*.@(js|css)",
        "headers": [
          {
            "key": "Cache-Control",
            "value": "public, max-age=31536000, immutable"
          }
        ]
      },
      {
        "source": "**",
        "headers": [
          {
            "key": "X-Frame-Options",
            "value": "DENY"
          },
          {
            "key": "X-Content-Type-Options",
            "value": "nosniff"
          }
        ]
      }
    ]
  }
}
```

---

## 5.7 Build and Deploy

### 5.7.1 Install Dependencies

```bash
cd frontend/
pnpm install
```

### 5.7.2 Build Production Bundle

```bash
# Set the production API URL first
VITE_API_BASE_URL=https://YOUR-CLOUD-RUN-URL.run.app pnpm run build
```

Or if using `.env.production`:

```bash
pnpm run build
```

Output is in `frontend/dist/`.

### 5.7.3 Deploy to Firebase Hosting

```bash
firebase deploy --only hosting
```

Output will include:
```
✔  Deploy complete!
Hosting URL: https://rag-gcp-YOUR-SUFFIX.web.app
```

---

## 5.8 Update Cloud Run CORS Settings

After knowing the Firebase Hosting URL, update the Cloud Run service's
`CORS_ORIGINS` environment variable:

```bash
gcloud run services update rag-backend \
  --region=us-central1 \
  --update-env-vars="CORS_ORIGINS=https://rag-gcp-YOUR-SUFFIX.web.app"
```

Or in Terraform (Phase 6), the `cors_origins` variable is parameterized.

---

## 5.9 Custom Domain (Optional)

To use your own domain instead of `*.web.app`:

1. Go to Firebase Console → Hosting → "Add custom domain"
2. Enter your domain (e.g., `chat.yourdomain.com`)
3. Add the provided TXT DNS record to verify ownership
4. Add the A/AAAA records to your DNS provider
5. Wait for SSL certificate propagation (~24 hours)

Firebase provides the SSL certificate automatically via Let's Encrypt.

---

## 5.10 Phase 5 Checklist

- [ ] `frontend/.env.production` created with Cloud Run URL
- [ ] `firebase-tools` installed globally
- [ ] `firebase login` completed
- [ ] Firebase project linked to GCP project
- [ ] `firebase init hosting` run from `frontend/`
- [ ] `frontend/firebase.json` contains SPA rewrite rule
- [ ] `pnpm run build` succeeds and creates `frontend/dist/`
- [ ] `firebase deploy --only hosting` succeeds
- [ ] Firebase Hosting URL opens app in browser
- [ ] API calls from browser reach Cloud Run (no CORS errors)
- [ ] Cloud Run `CORS_ORIGINS` updated with Firebase Hosting URL

---

## Next Phase

➡️ [Phase 6 — Terraform Infrastructure as Code](./phase-6-terraform-iac.md)
