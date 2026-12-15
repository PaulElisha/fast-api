from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
  model_config = SettingsConfigDict(env_file=".env", extra="ignore")

  CORS_ORIGIN: str
  DB_URL: str
  ALG: str
  JWT_SECRET: str
  REFRESH_SECRET: str
  REFRESH_MS: int
  AUTH_MS: int
  EMAIL_MS: int


settings = Settings()
