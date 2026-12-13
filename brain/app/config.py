"""Configuração carregada de variáveis de ambiente e de um arquivo .env local."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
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
    nvidia_timeout_seconds: float = Field(default=60.0, gt=0, le=3600)
    nvidia_max_tokens: int = Field(default=768, ge=1, le=2048)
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
    simulation_start_time: str = Field(default="06:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    simulation_day_length_seconds: int = Field(default=86_400, ge=1, le=31_536_000)
    simulation_observe_seconds: int = Field(default=30, ge=0, le=86_400)
    simulation_inspect_seconds: int = Field(default=120, ge=0, le=86_400)
    simulation_approach_seconds_per_meter: int = Field(default=1, ge=0, le=86_400)
    simulation_eat_seconds: int = Field(default=60, ge=0, le=86_400)
    simulation_drink_seconds: int = Field(default=30, ge=0, le=86_400)
    simulation_wait_seconds_per_tick: int = Field(default=60, ge=0, le=86_400)
    simulation_rest_seconds_per_tick: int = Field(default=3600, ge=0, le=86_400)
    simulation_madrugada_end_hour: int = Field(default=5, ge=1, le=23)
    simulation_amanhecer_end_hour: int = Field(default=7, ge=2, le=23)
    simulation_manha_end_hour: int = Field(default=12, ge=3, le=23)
    simulation_tarde_end_hour: int = Field(default=17, ge=4, le=23)
    simulation_entardecer_end_hour: int = Field(default=19, ge=5, le=23)

    @model_validator(mode="after")
    def validate_simulation_solar_periods(self) -> "Settings":
        periods = (
            self.simulation_madrugada_end_hour, self.simulation_amanhecer_end_hour,
            self.simulation_manha_end_hour, self.simulation_tarde_end_hour,
            self.simulation_entardecer_end_hour,
        )
        if any(left >= right for left, right in zip(periods, periods[1:])):
            raise ValueError("simulation solar period boundaries must be strictly increasing")
        return self

    def simulation_clock_options(self, start_time: str | None = None) -> dict[str, object]:
        from app.simulation.clock import (
            MICROSECONDS_PER_SECOND, ActionDurationPolicy, SolarPeriodBoundaries,
        )

        seconds = {
            "observe": self.simulation_observe_seconds,
            "inspect": self.simulation_inspect_seconds,
            "approach": 0,
            "eat": self.simulation_eat_seconds,
            "drink": self.simulation_drink_seconds,
            "wait": 0,
            "rest": 0,
        }
        policy = ActionDurationPolicy(
            {name: value * MICROSECONDS_PER_SECOND for name, value in seconds.items()},
            {
                ("approach", "distance_m"): self.simulation_approach_seconds_per_meter * MICROSECONDS_PER_SECOND,
                ("wait", "ticks"): self.simulation_wait_seconds_per_tick * MICROSECONDS_PER_SECOND,
                ("rest", "ticks"): self.simulation_rest_seconds_per_tick * MICROSECONDS_PER_SECOND,
            },
        )
        boundaries = SolarPeriodBoundaries(
            self.simulation_madrugada_end_hour, self.simulation_amanhecer_end_hour,
            self.simulation_manha_end_hour, self.simulation_tarde_end_hour,
            self.simulation_entardecer_end_hour,
        )
        return {
            "start_time": start_time or self.simulation_start_time,
            "day_length_us": self.simulation_day_length_seconds * MICROSECONDS_PER_SECOND,
            "duration_policy": policy,
            "solar_boundaries": boundaries,
        }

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
