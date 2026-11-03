"""Parametres globaux lus depuis l'environnement (prefixe AQRS_) et le fichier .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = PROJECT_ROOT / "backend"
CONFIG_DIR = PROJECT_ROOT / "config"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AQRS_", env_file=str(PROJECT_ROOT / ".env"), extra="ignore")

    env: str = "dev"
    # SQLite par defaut pour que les tests et la demo tournent sans Docker ; Postgres/Timescale via .env.
    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'var' / 'aqrs.db').as_posix()}"
    redis_url: str | None = None
    mlflow_uri: str | None = None  # None => dossier local backend/var/mlruns
    ai_mode: str = "auto"  # auto | none
    data_dir: Path = BACKEND_ROOT / "var"
    reports_dir: Path = PROJECT_ROOT / "reports"
    api_port: int = 8100
    allow_network: bool = True
    cors_origins: str = "http://localhost:3100,http://127.0.0.1:3100"

    @property
    def mlflow_tracking_uri(self) -> str:
        if self.mlflow_uri:
            return self.mlflow_uri
        return f"sqlite:///{(self.data_dir / 'mlflow.db').resolve().as_posix()}"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
