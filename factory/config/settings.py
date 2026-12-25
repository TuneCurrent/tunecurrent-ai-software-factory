from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FACTORY_",
        env_file=(".factory/db.env", ".env"),
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = Field(default="TuneCurrent Factory", min_length=1)
    ollama_url: HttpUrl = HttpUrl("http://127.0.0.1:11434")
    ollama_model: Literal["qwen4:latest"] = "qwen4:latest"
    inference_concurrency: int = Field(default=1, ge=1, le=1)
    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=55436, ge=1, le=65535)
    postgres_user: str = "factory"
    postgres_db: str = "factory"
    postgres_password: SecretStr | None = None
    test_password: SecretStr | None = None
    redis_host: str = "localhost"
    r2_bucket: str = "factory-local"
    ollama_connect_timeout: float = Field(default=5, gt=0, le=60)
    ollama_read_timeout: float = Field(default=180, gt=0, le=900)
    ollama_queue_timeout: float = Field(default=30, gt=0, le=900)
    ollama_max_output_tokens: int = Field(default=512, ge=1, le=4096)

    @field_validator("ollama_url", mode="before")
    @classmethod
    def local_endpoint(cls, value: object) -> object:
        if str(value).removesuffix("/") not in {
            "http://127.0.0.1:11434",
            "http://host.docker.internal:11434",
        }:
            raise ValueError("Expected a local Ollama origin")
        return value
