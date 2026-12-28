from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
  model_config = SettingsConfigDict(env_file=".env", extra="ignore")

  CORS_ORIGIN: str

  # Postgres
  DB_URL: str
  DB_NAME: str
  PG_USER: str
  PG_PASS: str

  # Celery
  CELERY_BROKER_URL: str
  CELERY_BACKEND_URL: str

  # Auth
  JWT_SECRET: str
  ALG: str
  REFRESH_SECRET: str
  REFRESH_MS: int
  AUTH_MS: int

  # Email
  EMAIL_MS: int
  MAIL_USERNAME: str
  MAIL_PASSWORD: str
  MAIL_FROM: str
  MAIL_PORT: int
  MAIL_SERVER: str
  MAIL_FROM_NAME: str


settings = Settings()
