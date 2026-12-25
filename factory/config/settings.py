from typing import Literal

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FACTORY_", env_file=".env", extra="ignore")

    app_name: str = Field(default="TuneCurrent Factory", min_length=1)
    ollama_url: HttpUrl = HttpUrl("http://127.0.0.1:11434")
    ollama_model: Literal["qwen4:latest"] = "qwen4:latest"
    inference_concurrency: int = Field(default=1, ge=1, le=1)
    postgres_host: str = "localhost"
    redis_host: str = "localhost"
    r2_bucket: str = "factory-local"
