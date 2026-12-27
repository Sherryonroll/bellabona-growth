"""Local-only configuration and public error vocabulary."""
from pathlib import Path
from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True)
    port: int = Field(8765, ge=1024, le=65535, validation_alias="GROWTH_PORT")
    ollama_base_url: Annotated[str, Field(pattern=r"^http://127\.0\.0\.1:11434$")] = "http://127.0.0.1:11434"
    ollama_model: Annotated[str, Field(pattern=r"^[a-z0-9._-]{1,48}:[a-z0-9._-]{1,20}$")] = "qwen3:4b"

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def invalid_model() -> Problem:
    return Problem(502, "invalid_model", "The model returned an incomplete or invalid result. Try again.")
