from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    import os
    settings = get_settings()
    os.environ["VERTEXAI_PROJECT"] = settings.gcp_project_id
    os.environ["VERTEXAI_LOCATION"] = "global"
    os.environ["VERTEX_PROJECT"] = settings.gcp_project_id
    os.environ["VERTEX_LOCATION"] = "global"
    app = FastAPI(title=settings.app_name, version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[],
        allow_origin_regex=r".*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)
    return app


app = create_app()





