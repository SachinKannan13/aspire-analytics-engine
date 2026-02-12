"""
API Key Authentication Middleware

Validates API keys for secure endpoint access.
"""
from fastapi import Security, HTTPException, status
from fastapi.security import APIKeyHeader
from typing import Optional
from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Define API key header
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: str = Security(api_key_header)) -> str:
    """
    Verify API key from request header.

    Args:
        api_key: API key from X-API-Key header

    Returns:
        Valid API key

    Raises:
        HTTPException: If API key is missing or invalid
    """
    if not api_key:
        logger.warning("api_key_missing", ip="request")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-API-Key header required"
        )

    # Get valid API keys from settings
    valid_keys = settings.API_KEYS

    if not valid_keys:
        # If no keys are configured, allow all requests but log a warning.
        # This prevents hard failures in development while still surfacing misconfiguration.
        logger.warning("no_api_keys_configured_allowing_all")
        return api_key

    if api_key not in valid_keys:
        logger.warning("invalid_api_key", key_prefix=api_key[:8])
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key"
        )

    logger.info("api_key_validated", key_prefix=api_key[:8])
    return api_key


def get_optional_api_key(api_key: str = Security(api_key_header)) -> Optional[str]:
    """
    Get API key if provided, but don't require it.
    Used for endpoints that work both with and without auth.
    """
    if api_key and api_key in settings.API_KEYS:
        return api_key
    return None
