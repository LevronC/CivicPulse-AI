"""Fail-closed API-key authentication for mutating endpoints."""

import hmac
import os

from fastapi import Header, HTTPException

from src.config import get_settings


def require_api_key(x_api_key: str = Header(default="")) -> None:
    production = bool(os.getenv("VERCEL")) or os.getenv("ENVIRONMENT", "").lower() == "production" or os.getenv("VERCEL_ENV") == "production"
    expected = os.getenv("API_KEY", "").strip() if production else get_settings().api.api_key
    if not expected or (production and expected == "dev-api-key"):
        raise HTTPException(status_code=503, detail="API authentication is not configured")
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
