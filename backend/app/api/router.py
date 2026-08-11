from fastapi import APIRouter

from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.api.routes.auth import router as auth_router
from app.api.routes.memory_routes import router as memory_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(chat_router, prefix="/api")
api_router.include_router(auth_router, prefix="/api")
api_router.include_router(memory_router, prefix="/api")


