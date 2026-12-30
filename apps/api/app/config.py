from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

PRODUCT_NAME_DEFAULT = "Ohun"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../../.env", ".env"), extra="ignore")

    product_name: str = PRODUCT_NAME_DEFAULT
    environment: str = "development"  # development | test | production
    app_url: str = "http://localhost:3000"
    api_url: str = "http://localhost:8000"
    database_url: str = "postgresql://localhost/ohun"

    # Better Auth publishes its key set here; FastAPI checks browser JWTs against it.
    auth_jwks_url: str = ""
    auth_issuer: str = ""
    auth_audience: str = ""

    storage_driver: str = "local"
    storage_dir: str = "../../.data/bucket"
    # Signs local storage links. Required outside development.
    storage_signing_key: str = "dev-only-signing-key"

    # Consent check (section 9). The speaker threshold must come from real recording pairs in phase 0
    # (evals/consent/threshold.py). Until that runs on consented recordings this default is provisional.
    consent_speaker_threshold: float = 0.5
    consent_words_min_score: float = 0.8
    consent_policy_version: str = "2026-12-30-draft"  # HUMAN: lawyer review of the consent text (section 9)

    fake_engines: bool = True
    enable_naija_engine: bool = False

    @property
    def async_database_url(self) -> str:
        """One DATABASE_URL for the repo; SQLAlchemy needs the asyncpg driver named."""
        return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    @property
    def jwks_url(self) -> str:
        return self.auth_jwks_url or f"{self.app_url}/api/auth/jwks"

    @property
    def issuer(self) -> str:
        return self.auth_issuer or self.app_url

    @property
    def audience(self) -> str:
        return self.auth_audience or self.app_url


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.environment == "production":
        if s.fake_engines:
            raise RuntimeError("FAKE_ENGINES must be false in production")
        if s.storage_signing_key == "dev-only-signing-key":
            raise RuntimeError("STORAGE_SIGNING_KEY must be set in production")
    return s
