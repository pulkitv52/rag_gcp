from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.database import close_document_store, initialize_document_store
from app.core.logger import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await initialize_document_store(get_settings())
    except Exception:
        await close_document_store()
        logger.exception("Cloud SQL initialization failed")
    yield
    await close_document_store()


def create_app() -> FastAPI:
    settings = get_settings()
    os.environ["VERTEXAI_PROJECT"] = settings.gcp_project_id
    os.environ["VERTEXAI_LOCATION"] = "global"
    os.environ["VERTEX_PROJECT"] = settings.gcp_project_id
    os.environ["VERTEX_LOCATION"] = "global"
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=[], allow_origin_regex=r".*", allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
    app.include_router(api_router)
    return app


app = create_app()