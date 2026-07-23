import os
from typing import Optional
from dotenv import load_dotenv
from pydantic.v1 import BaseSettings, Field, validator

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENV_FILE = os.path.join(BASE_DIR, ".env")
load_dotenv(ENV_FILE, override=True)

class Settings(BaseSettings):
    PROJECT_NAME: str = "Welfare & SACCO System"
    API_V1_STR: str = "/api/v1"
    
    # Security
    JWT_SECRET: str = Field(default="supersecretjwtkey1234567890!")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 1 week
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 30  # 30 days

    # Databases
    DATABASE_URL: str = Field(default="postgresql+asyncpg://postgres:postgres_password@db:5432/welfare_db")
    # For sync connections (e.g. Alembic, migrations, simple tools)
    SYNC_DATABASE_URL: str = Field(default="postgresql://postgres:postgres_password@db:5432/welfare_db")
    
    # Redis & Celery
    REDIS_URL: str = Field(default="redis://redis:6379/0")

    # M-Pesa Daraja API
    MPESA_ENVIRONMENT: str = "sandbox"  # sandbox or production
    
    @validator("MPESA_ENVIRONMENT", pre=True, always=True)
    def force_sandbox(cls, v: str) -> str:
        return "sandbox"
    MPESA_CONSUMER_KEY: str = Field(default="", env="DARAJA_CONSUMER_KEY")
    MPESA_CONSUMER_SECRET: str = Field(default="", env="DARAJA_CONSUMER_SECRET")
    MPESA_SHORTCODE: str = Field(default="174379", env="DARAJA_BUSINESS_SHORTCODE")
    MPESA_PASSKEY: str = Field(default="bfb279f9aa9bdbcf158e97dd71a467cd2e0c893059b10f78e6b72ada1ed2c919", env="DARAJA_PASSKEY")
    MPESA_CALLBACK_URL: str = Field(default="https://example.com/api/v1/mpesa/callback", env="DARAJA_CALLBACK_URL")
    MPESA_INITIATOR_NAME: str = "saccouser"
    MPESA_CREDENTIAL: str = "SecurityCredential"
    MPESA_B2C_SHORTCODE: str = "600000"

    # WhatsApp Business Cloud API
    WHATSAPP_PHONE_NUMBER_ID: str = Field(default="", env="WHATSAPP_PHONE_NUMBER_ID")
    WHATSAPP_BUSINESS_ACCOUNT_ID: str = Field(default="", env="WHATSAPP_BUSINESS_ACCOUNT_ID")
    WHATSAPP_TOKEN: str = Field(default="", env=["WHATSAPP_TOKEN", "WHATSAPP_ACCESS_TOKEN"])
    WHATSAPP_VERIFY_TOKEN: str = Field(default="my_sacco_secret_token_2026", env="WHATSAPP_VERIFY_TOKEN")
    WHATSAPP_API_URL: str = "https://graph.facebook.com/v19.0"

    @validator("WHATSAPP_TOKEN", pre=True, always=True)
    def clean_whatsapp_token(cls, v: str) -> str:
        token = v or os.getenv("WHATSAPP_TOKEN", "") or os.getenv("WHATSAPP_ACCESS_TOKEN", "")
        if token:
            token = token.strip().strip('"').strip("'").strip()
        return token

    # AI Configurations
    OPENAI_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    AI_PROVIDER: str = "gemini" # "openai" or "gemini"
    AI_MODEL: str = "gemini-1.5-flash"
    VECTOR_DB_DIMENSION: int = 1536 # OpenAI text-embedding-3-small (1536) or Gemini (768)

    # Core Financial Rules
    LOAN_ELIGIBILITY_MULTIPLIER: float = 3.0 # Maximum loan is 3x contributions
    DEFAULT_LOAN_INTEREST_RATE: float = 0.01 # 1% monthly flat rate, or as configured
    LIPA_MDOGO_MDOGO_OVERDUE_DAYS_LOCK: int = 3 # Lock device if 3 days overdue

    class Config:
        env_file = ENV_FILE
        env_file_encoding = "utf-8"
        extra = "ignore"

settings = Settings()
