# Phase 2 — Firestore Migration (NoSQL Models, Auth & Conversations)

**Objective**: Replace PostgreSQL (SQLAlchemy + asyncpg) with Google Cloud Firestore.
This phase covers: user authentication and conversation history persistence.

---

## 2.1 Firestore Data Model Design

Firestore is a NoSQL document database. Each row in your SQL tables becomes a
**Firestore document** inside a **collection**.

### Collection Map

| SQL Table | Firestore Collection | Document ID Strategy |
|-----------|---------------------|----------------------|
| `users` | `users` | UUID string (e.g. `"a1b2c3..."`) |
| `conversations` | `conversations` | UUID string |

### `users` Document Schema

```json
{
  "id": "uuid-string",
  "username": "pulkit",
  "email": "pulkit@example.com",
  "full_name": "Pulkit Verma",
  "hashed_password": "$2b$12$...",
  "created_at": "2026-06-05T09:00:00Z"
}
```

### `conversations` Document Schema

```json
{
  "id": "uuid-string",
  "user_id": "uuid-string",
  "title": "Architecture discussion",
  "messages": [
    {
      "role": "user",
      "content": "How does Cloud Run work?",
      "created_at": "2026-06-05T09:01:00Z"
    },
    {
      "role": "assistant",
      "content": "Cloud Run is a managed compute platform...",
      "created_at": "2026-06-05T09:01:05Z"
    }
  ],
  "created_at": "2026-06-05T09:01:00Z",
  "updated_at": "2026-06-05T09:01:05Z"
}
```

---

## 2.2 Dependency Changes

### `backend/pyproject.toml`

**Remove**:
```toml
"sqlalchemy>=2.0,<3",
"asyncpg>=0.29,<1",
```

**Add**:
```toml
"google-cloud-firestore>=2.19.0,<3",
```

**Full updated `[project] dependencies` block**:
```toml
dependencies = [
  "fastapi>=0.115,<1",
  "httpx>=0.27,<1",
  "pydantic-settings>=2.6,<3",
  "uvicorn[standard]>=0.30,<1",
  "pyjwt>=2.8,<3",
  "bcrypt>=4.1,<5",
  "python-multipart>=0.0.18",
  "google-cloud-firestore>=2.19.0,<3",
  "litellm>=1.40.0,<2",
]
```

---

## 2.3 Configuration Changes

### `backend/app/core/config.py`

**Remove** these settings fields:
```python
redis_url: str = ...
database_url: str = ...
qdrant_url: str = ...
qdrant_collection_name: str = ...
minio_endpoint: str = ...
minio_access_key: str = ...
minio_secret_key: str = ...
```

**Add** these settings fields:
```python
gcp_project_id: str = ""
firestore_database_id: str = "(default)"
```

### `.env` File

**Remove**:
```env
REDIS_URL=...
DATABASE_URL=...
QDRANT_URL=...
QDRANT_COLLECTION_NAME=...
MINIO_ENDPOINT=...
MINIO_ACCESS_KEY=...
MINIO_SECRET_KEY=...
```

**Add**:
```env
GCP_PROJECT_ID=rag-gcp-YOUR-SUFFIX
FIRESTORE_DATABASE_ID=(default)
# For local dev – path to your service account key or leave empty if using ADC
GOOGLE_APPLICATION_CREDENTIALS=/path/to/terraform-sa-key.json
```

---

## 2.4 Firestore Client Module

### [NEW] `backend/app/core/firestore.py`

```python
from google.cloud import firestore
from app.core.config import get_settings

_client: firestore.AsyncClient | None = None

def get_firestore_client() -> firestore.AsyncClient:
    """Return a singleton AsyncClient; initializes on first call."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = firestore.AsyncClient(
            project=settings.gcp_project_id or None,
            database=settings.firestore_database_id,
        )
    return _client
```

FastAPI dependency (used in route signatures):
```python
from app.core.firestore import get_firestore_client
from google.cloud import firestore

def get_db() -> firestore.AsyncClient:
    return get_firestore_client()
```

### [DELETE] `backend/app/core/database.py`

Remove completely. All SQLAlchemy engine/session code is replaced by the Firestore client above.

---

## 2.5 Remove SQLAlchemy Models

Delete the following files (Pydantic schemas in `app/schemas/` already cover serialization):

- `backend/app/models/base.py`
- `backend/app/models/user.py`
- `backend/app/models/document.py`
- `backend/app/models/conversation.py`

Update `backend/app/models/__init__.py` to be empty or delete it.

---

## 2.6 Rewrite Authentication

### `backend/app/core/security.py`

Replace the `AsyncSession` dependency and `select(User)` query with Firestore:

```python
import uuid
from datetime import datetime, timedelta, UTC
import jwt
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from google.cloud import firestore
from app.core.config import get_settings
from app.core.firestore import get_firestore_client

settings = get_settings()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/token", auto_error=True)

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))

def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(UTC) + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> dict:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        user_id: str = payload.get("sub")
        if not user_id:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception

    user_doc = await db.collection("users").document(user_id).get()
    if not user_doc.exists:
        raise credentials_exception

    return {"id": user_id, **user_doc.to_dict()}
```

> [!NOTE]
> The `User` SQLAlchemy model is gone. All routes now receive a plain `dict` from `get_current_user`.
> You will update route type hints from `User` → `dict` throughout `auth.py`, `chat.py`, and `documents.py`.

---

## 2.7 Rewrite Auth Routes

### `backend/app/api/routes/auth.py`

```python
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from google.cloud import firestore
from app.core.firestore import get_firestore_client
from app.core.security import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])

class UserRegisterRequest(BaseModel):
    username: str
    email: str
    full_name: str
    password: str

class UserAuthResponse(BaseModel):
    id: str
    username: str
    email: str
    full_name: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str

@router.post("/register", response_model=UserAuthResponse, status_code=201)
async def register(
    payload: UserRegisterRequest,
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> UserAuthResponse:
    username = payload.username.strip()
    email = payload.email.strip().lower()
    full_name = payload.full_name.strip()

    # Check uniqueness
    existing_by_username = await db.collection("users").where(
        filter=firestore.FieldFilter("username", "==", username)
    ).limit(1).get()
    if existing_by_username:
        raise HTTPException(400, "Username already registered")

    existing_by_email = await db.collection("users").where(
        filter=firestore.FieldFilter("email", "==", email)
    ).limit(1).get()
    if existing_by_email:
        raise HTTPException(400, "Email already registered")

    user_id = str(uuid.uuid4())
    user_data = {
        "id": user_id,
        "username": username,
        "email": email,
        "full_name": full_name,
        "hashed_password": hash_password(payload.password),
        "created_at": firestore.SERVER_TIMESTAMP,
    }
    await db.collection("users").document(user_id).set(user_data)

    return UserAuthResponse(id=user_id, username=username, email=email, full_name=full_name)

@router.post("/token", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> TokenResponse:
    results = await db.collection("users").where(
        filter=firestore.FieldFilter("username", "==", form_data.username.strip())
    ).limit(1).get()

    if not results:
        raise HTTPException(401, "Incorrect username or password",
                            headers={"WWW-Authenticate": "Bearer"})

    user = results[0].to_dict()
    if not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(401, "Incorrect username or password",
                            headers={"WWW-Authenticate": "Bearer"})

    token = create_access_token({"sub": user["id"]})
    return TokenResponse(access_token=token, token_type="bearer")

@router.get("/me", response_model=UserAuthResponse)
async def get_me(current_user: dict = Depends(get_current_user)) -> UserAuthResponse:
    return UserAuthResponse(**{k: current_user[k] for k in ["id", "username", "email", "full_name"]})
```

---

## 2.8 Rewrite Chat / Conversation Routes

The conversation logic in `backend/app/api/routes/chat.py` currently uses SQLAlchemy.
Here is the Firestore equivalent for each operation:

### _ensure_conversation

```python
async def _ensure_conversation(
    db: firestore.AsyncClient,
    conversation_id: str | None,
    user_id: str,
) -> dict:
    if conversation_id:
        doc = await db.collection("conversations").document(conversation_id).get()
        if doc.exists:
            data = doc.to_dict()
            if data["user_id"] == user_id:
                return data

    # Create new conversation
    new_id = str(uuid.uuid4())
    now = datetime.now(UTC).isoformat()
    conv_data = {
        "id": new_id,
        "user_id": user_id,
        "title": "New conversation",
        "messages": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.collection("conversations").document(new_id).set(conv_data)
    return conv_data
```

### _append_message

```python
async def _append_message(
    db: firestore.AsyncClient,
    conversation: dict,
    message: ChatMessage,
) -> dict:
    message_dict = {
        "role": message.role.value,
        "content": message.content,
        "created_at": message.created_at.isoformat() if message.created_at else datetime.now(UTC).isoformat(),
    }
    if message.image_base64:
        message_dict["image_base64"] = message.image_base64

    new_messages = list(conversation.get("messages", [])) + [message_dict]
    now = datetime.now(UTC).isoformat()

    title = conversation["title"]
    if message.role == MessageRole.user and title == "New conversation":
        compact = " ".join(message.content.split())
        title = compact[:45].rstrip() + "..." if len(compact) > 48 else compact

    update_data = {
        "messages": new_messages,
        "updated_at": now,
        "title": title,
    }
    await db.collection("conversations").document(conversation["id"]).update(update_data)
    return {**conversation, **update_data}
```

### List / Get / Delete Conversations

```python
# List
docs = await db.collection("conversations") \
    .where(filter=firestore.FieldFilter("user_id", "==", user_id)) \
    .order_by("updated_at", direction=firestore.Query.DESCENDING) \
    .get()

# Get single
doc = await db.collection("conversations").document(conversation_id).get()

# Delete
await db.collection("conversations").document(conversation_id).delete()
```

---

## 2.9 Rewrite Document Metadata Routes

### `backend/app/api/routes/documents.py`

```python
# Save after upload
doc_id = str(uuid.uuid4())
doc_data = {
    "id": doc_id,
    "user_id": current_user["id"],
    "filename": filename,
    "uploaded_at": datetime.now(UTC).isoformat(),
}
await db.collection("documents").document(doc_id).set(doc_data)

# List documents for a user
results = await db.collection("documents") \
    .where(filter=firestore.FieldFilter("user_id", "==", current_user["id"])) \
    .order_by("uploaded_at", direction=firestore.Query.DESCENDING) \
    .get()

# Delete document
await db.collection("documents").document(document_id).delete()
```

---

## 2.10 Update `main.py`

Remove the SQLAlchemy `lifespan` startup handler (table creation) since Firestore
is schema-less and collections are created lazily on first write:

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.router import api_router
from app.core.config import get_settings

def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)
    return app

app = create_app()
```

---

## 2.11 Required Firestore Indexes

Firestore auto-indexes single fields. The following **composite indexes** must be created for
multi-field queries (Terraform in Phase 6 handles this automatically):

| Collection | Fields | Reason |
|-----------|--------|--------|
| `conversations` | `user_id` (ASC) + `updated_at` (DESC) | List conversations ordered by last update |
| `documents` | `user_id` (ASC) + `uploaded_at` (DESC) | List documents ordered by upload date |
| `vector_chunks` | `user_id` (ASC) + `embedding` (VECTOR) | Vector search per user (Phase 3) |

---

## 2.12 Phase 2 Checklist

- [ ] `pyproject.toml` updated (SQLAlchemy/asyncpg/qdrant removed, firestore added)
- [ ] `.env` updated (DB/Redis/Qdrant/MinIO vars removed, GCP vars added)
- [ ] `config.py` updated
- [ ] `firestore.py` created
- [ ] `database.py` deleted
- [ ] `app/models/` SQLAlchemy files deleted
- [ ] `security.py` rewritten
- [ ] `auth.py` rewritten
- [ ] `chat.py` rewritten (conversation CRUD)
- [ ] `documents.py` rewritten (metadata CRUD)
- [ ] `main.py` lifespan removed
- [ ] Local test: `uvicorn app.main:app --reload` starts without errors
- [ ] Manual test: register user, login, create conversation

---

## Next Phase

➡️ [Phase 3 — Vector Search Migration (Qdrant → Firestore Vector)](./phase-3-vector-migration.md)
