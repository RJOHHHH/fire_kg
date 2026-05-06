import secrets

from fastapi import Header, HTTPException, status

from app.config import settings


async def require_api_token(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    """Require a static API token when APP_API_TOKEN is configured."""
    expected = settings.app_api_token.strip()
    if not expected:
        return
    provided = (x_api_key or "").strip()
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少或无效的 API Token",
        )
