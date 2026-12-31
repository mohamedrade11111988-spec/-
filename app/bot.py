"""Telegram long-polling process. Only the configured owner chat is accepted."""
import logging
import threading

from app.core.config import get_settings
from app.db.session import session
from app.exchange.bitget import BitgetSpot
from app.telegram.api import call
from app.telegram.handlers import MENU, handle, is_secret_step

log = logging.getLogger("telegram.bot")


def main(stop_event: threading.Event | None = None):
    logging.basicConfig(level=logging.INFO)
    stop_event = stop_event or threading.Event()
    settings = get_settings()

    if not settings.telegram_bot_token:
        log.error("Telegram bot not started: TELEGRAM_BOT_TOKEN is not configured")
        return
    if not settings.telegram_chat_id:
        log.error("Telegram bot not started: TELEGRAM_CHAT_ID is not configured")
        return

    owner = str(settings.telegram_chat_id).strip()
    key = settings.encryption_key and settings.encryption_key.get_secret_value()
    keyboard = {"keyboard": [MENU[:2], MENU[2:4], MENU[4:]], "resize_keyboard": True}
    public, state, offset = BitgetSpot(), {}, 0

    try:
        # This application uses long polling. A configured webhook prevents getUpdates.
        call("deleteWebhook", drop_pending_updates=False)
        identity = call("getMe")
        log.info("Telegram polling started for bot @%s; owner chat configured", identity.get("username", "unknown"))
    except Exception as exc:
        log.error("Telegram startup failed (%s); check token and webhook configuration", type(exc).__name__)
        return

    while not stop_event.is_set():
        try:
            updates = call("getUpdates", offset=offset, timeout=25, allowed_updates=["message"])
            for update in updates:
                offset = update["update_id"] + 1
                msg = update.get("message") or {}
                chat = msg.get("chat", {})
                if str(chat.get("id")) != owner or chat.get("type") != "private":
                    continue
                message_text = msg.get("text")
                if not message_text:
                    call("sendMessage", chat_id=owner, text="أرسل أمراً نصياً أو /start لعرض القائمة.", reply_markup=keyboard)
                    continue
                if is_secret_step(state):
                    try:
                        call("deleteMessage", chat_id=owner, message_id=msg["message_id"])
                    except Exception as exc:
                        log.warning("Could not delete credential message (%s)", type(exc).__name__)
                with session() as db:
                    reply = handle(message_text, state, db, public, key)
                call("sendMessage", chat_id=owner, text=reply, reply_markup=keyboard)
        except Exception as exc:
            log.error("Telegram polling iteration failed (%s)", type(exc).__name__)
            stop_event.wait(5)


if __name__ == "__main__":
    main()
