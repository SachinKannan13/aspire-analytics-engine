from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import Optional, List, Union

class Settings(BaseSettings):
    # LLM APIs
    ANTHROPIC_API_KEY: Optional[str] = None
    OPENROUTER_API_KEY: Optional[str] = None

    # LLM Provider (anthropic or openrouter)
    LLM_PROVIDER: str = "openrouter"

    # Model configuration
    LLM_MODEL: str = "claude-sonnet-4-5-20250929"
    OPENROUTER_MODEL: str = "openrouter/auto"

    # Supabase Configuration
    SUPABASE_URL: Optional[str] = None
    SUPABASE_SERVICE_KEY: Optional[str] = None
    ENABLE_SUPABASE: bool = False  # Enable Supabase data source
    EXPORT_SUPABASE_DATA: bool = True  # Export fetched data to CSV
    SUPABASE_EXPORT_DIR: str = "data_exports"  # Directory for Supabase exports

    # API Authentication (stored as string, parsed to list)
    # By default, include a built-in key for the web UI so it works out of the box.
    API_KEYS: Union[str, List[str]] = "web_ui_internal"

    # Test Mode
    ENABLE_TEST_MODE: bool = True
    TEST_SESSION_TTL_HOURS: int = 2

    # Application
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    @field_validator('API_KEYS', mode='before')
    @classmethod
    def parse_api_keys(cls, v):
        """Parse API_KEYS from comma-separated string or list"""
        if isinstance(v, str):
            if not v or v.strip() == "":
                return []
            # Split by comma and strip whitespace
            return [key.strip() for key in v.split(',') if key.strip()]
        elif isinstance(v, list):
            return v
        return []

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"  # Ignore extra fields in .env

settings = Settings()
