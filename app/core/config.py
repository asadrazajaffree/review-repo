from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./erp.db"
    api_prefix: str = "/api/v1"

    model_config = SettingsConfigDict(env_prefix="ERP_", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
