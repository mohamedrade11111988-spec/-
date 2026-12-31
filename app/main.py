"""HTTP application entry point; bot and paper worker are supervised by start.sh."""
from fastapi import FastAPI

from app.core.config import get_settings
from app.dashboard.api import router

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.3.0")
app.include_router(router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """HTTP process health only; background process health is reported in Railway logs."""
    return {
        "status": "ok",
        "environment": settings.app_env,
        "telegram_bot": "separate_process",
        "worker": "separate_process",
    }
