"""HTTP application entry point."""
from fastapi import FastAPI

from app.core.config import get_settings
from app.dashboard.api import router

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")
app.include_router(router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Basic process health; does not imply exchange or database readiness."""
    return {"status": "ok", "environment": settings.app_env}
