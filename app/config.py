from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://twiggy:twiggy@localhost:5432/twiggy"
    enforce_open_hours: bool = False
    sim_speed: float = Field(default=10, gt=0)
    public_base_url: str = "http://localhost:8000"
    port: int = Field(default=8000, gt=0, lt=65536)
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_fallback_model: str = ""
    llm_price_in_per_mtok: float = Field(default=0.0, ge=0)
    llm_price_out_per_mtok: float = Field(default=0.0, ge=0)
    llm_max_tokens: int = Field(default=800, gt=0)
    llm_requests_per_minute: int = Field(default=0, ge=0)
    agent_max_steps: int = Field(default=8, gt=0, le=20)
    version: str = Field(default="dev", validation_alias="RAILWAY_GIT_COMMIT_SHA")


settings = Settings()
