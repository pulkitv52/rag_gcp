from functools import lru_cache
from typing import Annotated, Any

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Atlas Chatbot"
    environment: str = "development"
    api_prefix: str = "/api"
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5175",
            "http://127.0.0.1:5175",
            "https://ask-atlas-504009.web.app",
            "https://ask-atlas-504009.firebaseapp.com",
        ]
    )
    cors_origin_regex: str = r"^https?://(localhost|127\.0\.0\.1|.*\.web\.app|.*\.firebaseapp\.com)(:\d+)?$"

    gcp_project_id: str = Field(
        default="ask-atlas-504009",
        validation_alias=AliasChoices("GCP_PROJECT_ID", "GOOGLE_CLOUD_PROJECT"),
    )
    firestore_database_id: str = Field(
        default="(default)",
        validation_alias=AliasChoices("FIRESTORE_DATABASE_ID"),
    )

    assistant_name: str = "Atlas"
    max_history_messages: int = 20
    nvidia_nim_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("NVIDIA_NIM_API_KEY", "NVIDIA_API_KEY"),
    )
    gemini_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_KEY"),
    )
    gemini_model: str = Field(
        default="vertex_ai/gemini-3.5-flash",
        validation_alias=AliasChoices("GEMINI_MODEL"),
    )
    nvidia_nim_api_base: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        validation_alias=AliasChoices("NVIDIA_NIM_API_BASE", "NVIDIA_API_BASE_URL"),
    )
    nvidia_model: str = "openai/gpt-oss-20b"
    nvidia_reasoning_effort: str = "medium"
    jwt_secret_key: str = Field(..., validation_alias=AliasChoices("JWT_SECRET_KEY"))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    assistant_system_prompt: str = (
        "You are Atlas, a helpful AI chatbot assistant. "
        "Give clear, accurate, concise answers and preserve useful context across turns."
    )
    assistant_timeout_seconds: float = 180.0
    executor_service_url: str = Field(
        default="https://rag-executor-272318884094.us-central1.run.app",
        validation_alias=AliasChoices("EXECUTOR_SERVICE_URL"),
    )


    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return ["http://localhost:5175"]

    @field_validator("nvidia_model", mode="before")
    @classmethod
    def normalize_nvidia_model(cls, value: Any) -> str:
        model = str(value).strip() if value is not None else "openai/gpt-oss-20b"
        if not model:
            return "openai/gpt-oss-20b"
        return model.removeprefix("nvidia_nim/")


@lru_cache
def get_settings() -> Settings:
    return Settings()




