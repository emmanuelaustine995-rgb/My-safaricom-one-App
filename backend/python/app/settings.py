from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = ""
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = Field(default=30, ge=5, le=1440)
    cors_origins: list[str] = Field(default_factory=lambda: [
        "https://emmanuelaustine995-rgb.github.io",
        "https://my-safaricom-one-app-mdm4.onrender.com",
        "https://safaricom.name.ng",
        "https://www.safaricom.name.ng",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ])
    daraja_environment: str = "sandbox"
    daraja_consumer_key: str = ""
    daraja_consumer_secret: str = ""
    daraja_shortcode: str = "174379"
    daraja_passkey: str = ""
    daraja_callback_url: str = ""
    daraja_transaction_type: str = "CustomerPayBillOnline"

    talksasa_api_key: str = ""
    talksasa_base_url: str = "https://bulksms.talksasa.com/api/v3"
    talksasa_sender_id: str = "TALKSASA"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
