"""HTTP application entry point."""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.dashboard.api import router

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run the Telegram long-polling bot alongside the API in a single Railway service."""
    settings = get_settings()
    stop_event = threading.Event()
    bot_thread = None

    if settings.telegram_bot_token and settings.telegram_chat_id:
        from app.bot import main as run_telegram_bot

        bot_thread = threading.Thread(
            target=run_telegram_bot,
            args=(stop_event,),
            name="telegram-polling",
            daemon=True,
        )
        bot_thread.start()
        app.state.telegram_bot = "starting"
        log.info("Telegram bot background thread started")
    else:
        app.state.telegram_bot = "not_configured"
        log.warning(
            "Telegram bot is disabled: configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID"
        )

    try:
        yield
    finally:
        stop_event.set()
        if bot_thread is not None:
            bot_thread.join(timeout=35)


settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)
app.include_router(router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Basic process health; does not imply exchange or database readiness."""
    return {
        "status": "ok",
        "environment": settings.app_env,
        "telegram_bot": getattr(app.state, "telegram_bot", "starting"),
    }
