import logging
import time

from app.core.config import get_settings
from app.db.session import session
from app.exchange.bitget import BitgetSpot
from app.telegram.api import call
from app.telegram.handlers import MENU, handle, is_secret_step
from app.telegram.panel import BUTTON as PANEL
from app.telegram.panel import RISK, grid_list, press, risk_menu


def inline(rows):
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in r] for r in rows]}


def on_button(query, owner, public):
    message = query.get("message") or {}
    chat = message.get("chat", {})
    if (str(query["from"]["id"]) != owner or str(chat.get("id")) != owner
            or chat.get("type") != "private"):
        return
    call("answerCallbackQuery", callback_query_id=query["id"])
    with session() as db:
        text, rows = press(query.get("data", ""), db, public)
    call("editMessageText", chat_id=owner, message_id=message["message_id"],
         text=text, reply_markup=inline(rows))


def main():
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    owner = str(settings.telegram_chat_id)
    key = settings.encryption_key and settings.encryption_key.get_secret_value()
    keyboard = {"keyboard": [MENU[i:i + 2] for i in range(0, len(MENU), 2)], "resize_keyboard": True}
    public, state, offset = BitgetSpot(), {}, 0
    while True:
        try:
            for update in call("getUpdates", offset=offset, timeout=30):
                offset = update["update_id"] + 1
                if "callback_query" in update:
                    on_button(update["callback_query"], owner, public)
                    continue
                msg = update.get("message") or {}
                chat = msg.get("chat", {})
                if str(chat.get("id")) != owner or chat.get("type") != "private":
                    continue
                if is_secret_step(state):  # remove the secret from the chat first
                    call("deleteMessage", chat_id=owner, message_id=msg["message_id"])
                if msg.get("text") in (PANEL, RISK):
                    state.clear()
                    with session() as db:
                        text, rows = grid_list(db) if msg["text"] == PANEL else risk_menu(db)
                    call("sendMessage", chat_id=owner, text=text, reply_markup=inline(rows))
                    continue
                with session() as db:
                    reply = handle(msg.get("text", ""), state, db, public, key)
                call("sendMessage", chat_id=owner, text=reply, reply_markup=keyboard)
        except Exception as exc:
            logging.error("bot: %s", type(exc).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
