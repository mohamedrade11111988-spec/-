"""HTTP application entry point."""
from fastapi import FastAPI

from app.core.config import get_settings

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Basic process health; does not imply exchange or database readiness."""
    return {"status": "ok", "environment": settings.app_env}
