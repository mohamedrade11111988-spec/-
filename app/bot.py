"""Telegram bot transport with a compact inline control panel."""
import logging
import threading

from app.core.config import get_settings
from app.db.session import session
from app.exchange.bitget import BitgetSpot
from app.telegram.api import call
from app.telegram.handlers import handle, is_secret_step
from app.telegram import panel

log = logging.getLogger("telegram.bot")

MAIN_MENU = [
    [("📊 الشبكات", "m:grids"), ("➕ شبكة ورقية", "m:add")],
    [("🎛 إدارة الشبكات", "m:manage"), ("🧺 مجموعة شبكات", "m:group")],
    [("⚙️ المخاطر", "m:risk"), ("🏠 الملخص", "m:summary")],
    [("🔑 مفاتيح Bitget", "m:keys"), ("📜 السجل", "m:log")],
    [("🛑 إيقاف الكل", "m:stop")],
]


def markup(rows=None):
    rows = rows if rows is not None else MAIN_MENU
    return {"inline_keyboard": [
        [{"text": label, "callback_data": data} for label, data in row]
        for row in rows
    ]}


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
    public, state, offset = BitgetSpot(), {}, 0

    try:
        call("deleteWebhook", drop_pending_updates=False)
        identity = call("getMe")
        log.info("Telegram inline bot started for @%s", identity.get("username", "unknown"))
    except Exception as exc:
        log.error("Telegram startup failed (%s); check token and webhook configuration", type(exc).__name__)
        return

    while not stop_event.is_set():
        try:
            updates = call("getUpdates", offset=offset, timeout=25,
                           allowed_updates=["message", "callback_query"])
            for update in updates:
                offset = update["update_id"] + 1

                query = update.get("callback_query")
                if query:
                    msg = query.get("message") or {}
                    chat = msg.get("chat", {})
                    actor = query.get("from", {})
                    if str(chat.get("id")) != owner or chat.get("type") != "private" or str(actor.get("id")) != owner:
                        call("answerCallbackQuery", callback_query_id=query["id"],
                             text="غير مصرح.")
                        continue
                    call("answerCallbackQuery", callback_query_id=query["id"])
                    data = query.get("data", "")
                    try:
                        with session() as db:
                            if data.startswith("m:"):
                                action = data[2:]
                                if action == "home":
                                    reply, rows = "لوحة التحكم الرئيسية\\nاختر العملية المطلوبة:", MAIN_MENU
                                elif action in ("grids", "manage"):
                                    reply, rows = panel.grid_list(db)
                                elif action == "risk":
                                    reply, rows = panel.risk_menu(db)
                                elif action == "summary":
                                    reply, rows = panel.summary(db, public), [[("⬅️ القائمة الرئيسية", "m:home")]]
                                else:
                                    command_map = {
                                        "add": "➕ شبكة ورقية",
                                        "group": "🧺 مجموعة شبكات",
                                        "keys": "🔑 مفاتيح Bitget",
                                        "stop": "🛑 إيقاف الكل",
                                        "log": "📜 السجل",
                                    }
                                    reply = handle(command_map[action], state, db, public, key)
                                    rows = MAIN_MENU if action == "stop" else [[("⬅️ القائمة الرئيسية", "m:home")]]
                                if action == "home":
                                    reply, rows = "لوحة التحكم الرئيسية\nاختر العملية المطلوبة:", MAIN_MENU
                            else:
                                reply, rows = panel.press(data, db, public)
                        call("editMessageText", chat_id=owner,
                             message_id=msg["message_id"], text=reply,
                             reply_markup=markup(rows))
                    except Exception as exc:
                        log.error("Telegram callback failed (%s)", type(exc).__name__)
                        call("sendMessage", chat_id=owner,
                             text="حدث خطأ أثناء تنفيذ الطلب. راجع السجل وحاول مرة أخرى.",
                             reply_markup=markup())
                    continue

                msg = update.get("message") or {}
                chat = msg.get("chat", {})
                if str(chat.get("id")) != owner or chat.get("type") != "private":
                    continue
                message_text = msg.get("text") or ""
                if message_text.startswith("/start"):
                    state.clear()
                    call("sendMessage", chat_id=owner,
                         text="مرحباً بك في لوحة Smart Grid\nالتداول الحالي ورقي فقط. اختر من لوحة التحكم:",
                         reply_markup=markup())
                    continue
                if not message_text:
                    call("sendMessage", chat_id=owner, text="استخدم أزرار لوحة التحكم أو أرسل /start.",
                         reply_markup=markup())
                    continue
                if is_secret_step(state):
                    try:
                        call("deleteMessage", chat_id=owner, message_id=msg["message_id"])
                    except Exception as exc:
                        log.warning("Could not delete credential message (%s)", type(exc).__name__)
                with session() as db:
                    reply = handle(message_text, state, db, public, key)
                call("sendMessage", chat_id=owner, text=reply, reply_markup=markup(
                    [[("⬅️ القائمة الرئيسية", "m:home")]]))
        except Exception as exc:
            log.error("Telegram polling iteration failed (%s)", type(exc).__name__)
            stop_event.wait(5)


if __name__ == "__main__":
    main()
