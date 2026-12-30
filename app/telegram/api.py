import logging

import httpx

from app.core.config import get_settings

logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs contain the bot token


def call(method: str, **params):
    token = get_settings().telegram_bot_token.get_secret_value()
    r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=params, timeout=40)
    r.raise_for_status()
    return r.json()["result"]


def notify(text: str):
    settings = get_settings()
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return
    try:
        call("sendMessage", chat_id=settings.telegram_chat_id, text=text)
    except Exception as exc:  # a Telegram outage must not stop trading logic
        logging.getLogger("telegram").warning("notify failed: %s", type(exc).__name__)
