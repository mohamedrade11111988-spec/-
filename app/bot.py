import logging
import time

import httpx

from app.core.config import get_settings
from app.db.session import session
from app.exchange.bitget import BitgetSpot
from app.telegram.api import call
from app.telegram.handlers import MENU, handle, is_secret_step

FAILED = "⚠️ تعذر تنفيذ الأمر. تحقق من «📊 الشبكات» قبل إعادة المحاولة."


def answer(msg, state, public, key, owner) -> str:
    """Run one command. A failure still gets a reply: Telegram will not redeliver it."""
    try:
        if is_secret_step(state):  # remove the secret from the chat first
            call("deleteMessage", chat_id=owner, message_id=msg["message_id"])
        with session() as db:
            return handle(msg.get("text", ""), state, db, public, key)
    except Exception as exc:
        state.clear()  # never resume a half-run command
        logging.error("bot command: %s", type(exc).__name__)  # details may hold secrets
        return FAILED


def send(**params):
    """Retry only when the connection was never made, so nothing is sent twice."""
    for delay in (1, 3):
        try:
            return call("sendMessage", **params)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            time.sleep(delay)
    return call("sendMessage", **params)


def main():
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    owner = str(settings.telegram_chat_id)
    key = settings.encryption_key and settings.encryption_key.get_secret_value()
    keyboard = {"keyboard": [MENU[:2], MENU[2:4], MENU[4:]], "resize_keyboard": True}
    public, state, offset = BitgetSpot(), {}, 0
    while True:
        try:
            for update in call("getUpdates", offset=offset, timeout=30):
                offset = update["update_id"] + 1
                msg = update.get("message") or {}
                chat = msg.get("chat", {})
                if str(chat.get("id")) != owner or chat.get("type") != "private":
                    logging.warning("bot: ignored a chat that does not match TELEGRAM_CHAT_ID")
                    continue
                reply = answer(msg, state, public, key, owner)
                send(chat_id=owner, text=reply, reply_markup=keyboard)
        except Exception as exc:
            # The status code only: the request URL contains the bot token.
            status = getattr(getattr(exc, "response", None), "status_code", "")
            logging.error("bot: %s %s", type(exc).__name__, status)
            time.sleep(5)


if __name__ == "__main__":
    main()
