import os
from pathlib import Path
from typing import List
from pydantic import BaseModel, ConfigDict, Field, model_validator
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR.parent / "data"

# Automatically load .env file from the backend folder if present
env_file_path = BASE_DIR / ".env"
if env_file_path.exists():
    load_dotenv(dotenv_path=env_file_path, override=False)
else:
    load_dotenv()

DEV_JWT_SECRET = "tara-secure-default-change-in-production-2026-xyz-token"
DEV_TELEMETRY_SECRET = "tara-esp32-hmac-shared-secret-key-32bytes"
DEV_ADMIN_PASSWORD = "Admin@TARA2026!"


class Settings(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    PROJECT_NAME: str = "TARA — Threat Assessment, Risk Analysis and Assurance"
    PROJECT_TITLE: str = "TARA: An AI-Assisted Vulnerability Detection, Risk Assessment, and Mitigation Platform for Water and Electricity Infrastructure"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "false").lower() in ("true", "1")
    
    # Secret Key for JWT & Internal Session Integrity
    SECRET_KEY: str = os.getenv("SECRET_KEY", DEV_JWT_SECRET)
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))
    
    ADMIN_BOOTSTRAP_PASSWORD: str = os.getenv("ADMIN_BOOTSTRAP_PASSWORD", "")

    WEB_PUSH_PUBLIC_KEY: str = os.getenv("WEB_PUSH_PUBLIC_KEY", "")
    WEB_PUSH_PRIVATE_KEY_FILE: str = os.getenv("WEB_PUSH_PRIVATE_KEY_FILE", "")
    WEB_PUSH_SUBJECT: str = os.getenv("WEB_PUSH_SUBJECT", "")

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR}/tara.db")
    
    # External APIs
    NVD_API_KEY: str = os.getenv("NVD_API_KEY", "")
    NVD_BASE_URL: str = os.getenv("NVD_BASE_URL", "https://services.nvd.nist.gov/rest/json/cves/2.0")
    CISA_KEV_URL: str = os.getenv("CISA_KEV_URL", "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json")
    
    # External Water & Electricity Grid APIs
    WATER_API_URL: str = os.getenv("WATER_API_URL", "")
    WATER_API_KEY: str = os.getenv("WATER_API_KEY", "")
    EIA_API_KEY: str = os.getenv("EIA_API_KEY", "") # U.S. Energy Information Administration API v2 key
    
    # Electricity Tariffs ($ / kWh) for building consumption calculation
    ELECTRICITY_TARIFF_STANDARD: float = float(os.getenv("ELECTRICITY_TARIFF_STANDARD", "0.14"))
    ELECTRICITY_TARIFF_PEAK: float = float(os.getenv("ELECTRICITY_TARIFF_PEAK", "0.22"))
    ELECTRICITY_TARIFF_OFFPEAK: float = float(os.getenv("ELECTRICITY_TARIFF_OFFPEAK", "0.09"))
    
    # Telemetry Security
    TELEMETRY_HMAC_SECRET: str = os.getenv("TELEMETRY_HMAC_SECRET", DEV_TELEMETRY_SECRET)
    TELEMETRY_MAX_CLOCK_SKEW_SECONDS: int = int(os.getenv("TELEMETRY_MAX_CLOCK_SKEW_SECONDS", "300"))
    
    # AI Assistant Configuration (Supports Google Gemini or OpenAI)
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

    LLM_API_KEY: str = os.getenv("GEMINI_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY", "")
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini" if os.getenv("GEMINI_API_KEY") else ("openai" if os.getenv("OPENAI_API_KEY") else "gemini"))
    LLM_MODEL: str = os.getenv("LLM_MODEL", os.getenv("GEMINI_MODEL", "gemini-3.5-flash"))
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "")
    
    # CORS
    CORS_ORIGINS: List[str] = Field(default_factory=lambda: (
        [origin.strip() for origin in os.environ["CORS_ORIGINS"].split(",") if origin.strip()]
        if "CORS_ORIGINS" in os.environ else
        ([] if os.getenv("ENVIRONMENT", "development") == "production" else [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8050",
        "http://127.0.0.1:8050",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ])
    ))

    @model_validator(mode="after")
    def validate_deployment(self):
        self.ENVIRONMENT = self.ENVIRONMENT.strip().lower()
        if self.ENVIRONMENT not in {"development", "test", "production"}:
            raise ValueError("ENVIRONMENT must be development, test, or production.")
        if self.ENVIRONMENT == "production":
            invalid = []
            if self.DEBUG:
                invalid.append("DEBUG must be disabled")
            if len(self.SECRET_KEY.strip().encode()) < 32 or self.SECRET_KEY in {DEV_JWT_SECRET, "replace-with-a-secure-random-secret-key-in-production"}:
                invalid.append("SECRET_KEY must be a non-default secret of at least 32 bytes")
            if len(self.TELEMETRY_HMAC_SECRET.strip().encode()) < 32 or self.TELEMETRY_HMAC_SECRET in {DEV_TELEMETRY_SECRET, "change-this-telemetry-hmac-secret-in-production"}:
                invalid.append("TELEMETRY_HMAC_SECRET must be a non-default secret of at least 32 bytes")
            if self.SECRET_KEY == self.TELEMETRY_HMAC_SECRET:
                invalid.append("JWT and telemetry secrets must differ")
            if self.ADMIN_BOOTSTRAP_PASSWORD and (
                len(self.ADMIN_BOOTSTRAP_PASSWORD.strip()) < 16 or self.ADMIN_BOOTSTRAP_PASSWORD == DEV_ADMIN_PASSWORD
            ):
                invalid.append("ADMIN_BOOTSTRAP_PASSWORD must be non-default and at least 16 characters")
            if invalid:
                raise ValueError("; ".join(invalid))
        return self


settings = Settings()
