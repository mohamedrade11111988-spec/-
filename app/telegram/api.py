import logging

import httpx

from app.core.config import get_settings

logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs contain the bot token
log = logging.getLogger("telegram.api")


def call(method: str, **params):
    token = get_settings().telegram_bot_token.get_secret_value()
    response = httpx.post(
        f"https://api.telegram.org/bot{token}/{method}",
        json=params,
        timeout=40,
    )
    if not response.is_success:
        # Telegram's response description is useful for diagnosis; never log the request URL or token.
        try:
            payload = response.json()
            description = str(payload.get("description", "Telegram API request failed"))
            error_code = payload.get("error_code", response.status_code)
        except (ValueError, TypeError):
            description = "Telegram returned a non-JSON error response"
            error_code = response.status_code
        log.error(
            "Telegram API method %s failed: HTTP %s, API code %s: %s",
            method,
            response.status_code,
            error_code,
            description[:300],
        )
    response.raise_for_status()
    return response.json()["result"]


def notify(text: str):
    settings = get_settings()
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return
    try:
        call("sendMessage", chat_id=settings.telegram_chat_id, text=text)
    except Exception as exc:  # a Telegram outage must not stop trading logic
        logging.getLogger("telegram").warning("notify failed: %s", type(exc).__name__)
