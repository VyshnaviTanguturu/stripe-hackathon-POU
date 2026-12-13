"""Application settings loaded from environment variables."""

from pydantic_settings import BaseSettings
import os
from typing import Optional


class Settings(BaseSettings):
    # Database
    #database_url: str = "postgresql+psycopg://pou:pou@localhost:5434/pou"
    database_url: str = "postgresql+psycopg://neondb_owner:npg_GYw9uK7PkNfs@ep-flat-sea-awh5dt9t-pooler.c-12.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    # Stripe
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_api_version: Optional[str] = None
    stripe_dashboard_base: str = "https://dashboard.stripe.com/test"

    # Azure OpenAI
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_deployment: str = "gpt-6.2-astra"
    azure_openai_api_version: str = "2025-01-01-preview"
    ai_timeout_seconds: int = 8

    # Anthropic (optional — for real Claude calls in AgentNow)
    anthropic_api_key: str = ""

    # Notary
    notary_hmac_key: str = ""

    # SDK
    pou_sdk_key: str = ""

    # URLs
    public_base_url: str = "http://localhost:5173"
    vite_api_url: str = "http://localhost:8000"
    # Base URL the backend uses to call its own API (SDK + demo self-calls).
    # Defaults to this process's port so it works on hosts that set $PORT.
    internal_api_url: str = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"

    # Demo
    team_prefix: str = "POU_"

    model_config = {"env_file": "../.env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
