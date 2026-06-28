import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # Database Configuration
    DB_ENGINE: str = "sqlite"  # 'sqlite' or 'postgres'
    DB_SQLITE_PATH: str = "candidates.db"
    
    # PostgreSQL Configuration
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_NAME: str = "deltasync"

    # Redis Configuration
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379

    # Google Sheets Configuration
    GOOGLE_SHEET_KEY: str = ""
    GOOGLE_SHEET_TAB: str = "Sheet1"
    GOOGLE_SERVICE_ACCOUNT_FILE: str = "service_account.json"
    USE_MOCK_SHEETS: bool = True

    # Sync Configuration
    SYNC_BATCH_SIZE: int = 1000

    # Rate Limiter Configuration
    RATE_LIMIT_TOKENS: int = 100
    RATE_LIMIT_REFILL_RATE: int = 10

    # Load from .env file relative to the src folder
    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
