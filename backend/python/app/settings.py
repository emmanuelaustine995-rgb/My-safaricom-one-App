from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = ""
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = Field(default=30, ge=5, le=1440)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
