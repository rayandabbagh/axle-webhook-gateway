from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite+aiosqlite:///./webhook_gateway.db"
    MAX_RETRY_ATTEMPTS: int = 5
    INITIAL_RETRY_DELAY_SECONDS: float = 1.0
    MAX_RETRY_DELAY_SECONDS: float = 300.0
    RETRY_BACKOFF_MULTIPLIER: float = 2.0
    WEBHOOK_TIMEOUT_SECONDS: float = 30.0
    WEBHOOK_SECRET: str = "axle_webhook_secret_key_2024"
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    class Config:
        env_file = ".env"
        extra = "allow"


settings = Settings()
