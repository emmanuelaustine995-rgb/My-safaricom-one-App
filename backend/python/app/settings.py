from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = ""
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = Field(default=30, ge=5, le=1440)
    cors_origins: list[str] = Field(default_factory=lambda: [
        "https://emmanuelaustine995-rgb.github.io",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ])
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
