from __future__ import annotations

from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    spapi_lwa_client_id: str = Field(alias="SPAPI_LWA_CLIENT_ID")
    spapi_lwa_client_secret: str = Field(alias="SPAPI_LWA_CLIENT_SECRET")
    spapi_lwa_refresh_token: str = Field(alias="SPAPI_LWA_REFRESH_TOKEN")
    aws_access_key_id: str = Field(alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str = Field(alias="AWS_SECRET_ACCESS_KEY")
    aws_region: str = Field(default="eu-west-1", alias="AWS_REGION")
    spapi_endpoint: Literal["EU", "NA", "FE"] = Field(default="EU", alias="SPAPI_ENDPOINT")
    postgres_dsn: str = Field(alias="POSTGRES_DSN")
    marketplace_ids: str = Field(alias="MARKETPLACE_IDS")
    timezone: str = Field(default="Europe/Madrid", alias="TIMEZONE")

    @property
    def marketplaces(self) -> list[str]:
        return [m.strip() for m in self.marketplace_ids.split(",") if m.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
