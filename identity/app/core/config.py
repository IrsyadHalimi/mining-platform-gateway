from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Mining Operations Centralized Identity Provider (OIDC / RS256)"
    database_url: str = "postgresql+psycopg2://postgres:12345678@localhost:5432/mining_identity_db"
    issuer_url: str = "http://127.0.0.1:8008"
    jwt_audience: str = "mining-operations-platform"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    keys_dir: str = "keys"
    cors_origins: str = "http://localhost:5170,http://127.0.0.1:5170,http://localhost:8000,http://127.0.0.1:8000"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def keys_path(self) -> Path:
        base = Path(__file__).resolve().parents[2]
        return (base / self.keys_dir).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
