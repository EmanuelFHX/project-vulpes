"""Configuração carregada de variáveis de ambiente e de um arquivo .env local."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configurações operacionais do backend."""

    app_name: str = "Raposa Artificial API"
    environment: str = "development"
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8000
    nvidia_api_key: SecretStr | None = None
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    nvidia_timeout_seconds: float = 60.0
    nvidia_max_tokens: int = Field(default=384, ge=1, le=2048)
    memory_db_path: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
        / "data"
        / "raposa-memory.sqlite3"
    )
    cognition_recent_memory_limit: int = Field(default=8, ge=0, le=50)
    cognition_rejected_action_limit: int = Field(default=8, ge=0, le=50)
    cognition_hypothesis_limit: int = Field(default=8, ge=0, le=50)
    cognition_discovery_limit: int = Field(default=4, ge=0, le=20)
    cognition_object_limit: int = Field(default=12, ge=1, le=50)
    cognition_context_max_chars: int = Field(default=12000, ge=1000, le=50000)
    cognition_learning_experience_limit: int = Field(default=3, ge=0, le=10)
    cognition_learning_semantic_limit: int = Field(default=3, ge=0, le=10)
    cognition_learning_procedural_limit: int = Field(default=2, ge=0, le=10)
    cognition_learning_evidence_limit: int = Field(default=2, ge=0, le=10)
    cognition_learning_context_max_chars: int = Field(default=2400, ge=200, le=10000)
    cognition_spatial_memory_limit: int = Field(default=5, ge=0, le=20)
    cognition_spatial_stale_after_ticks: int = Field(default=20, ge=1, le=10000)
    cognition_learning_continuity_id: str | None = Field(default=None, min_length=1, max_length=128)
    cognition_max_cycles: int = Field(default=5, ge=1, le=20)

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Retorna uma instância reutilizável das configurações."""
    return Settings()
