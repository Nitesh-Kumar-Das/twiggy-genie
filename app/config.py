from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://twiggy:twiggy@localhost:5432/twiggy"
    enforce_open_hours: bool = False
    sim_speed: float = Field(default=10, gt=0)
    public_base_url: str = "http://localhost:8000"
    version: str = Field(default="dev", validation_alias="RAILWAY_GIT_COMMIT_SHA")


settings = Settings()
