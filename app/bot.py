"""Telegram bot transport with a compact inline control panel."""
import logging
import threading

from app.core.config import get_settings
from app.db.session import session
from app.db.locks import process_lock
from sqlalchemy import text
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


def _menu_action(action, db, public, state, key):
    back = [[("⬅️ القائمة الرئيسية", "m:home")]]
    if action == "home":
        return panel.home(db, public), MAIN_MENU
    if action in ("grids", "manage"):
        reply, rows = panel.grid_list(db)
        return reply, rows + back
    if action == "risk":
        reply, rows = panel.risk_menu(db)
        return reply, rows + back
    if action == "summary":
        return panel.summary(db, public), back
    commands = {
        "add": "➕ شبكة ورقية",
        "group": "🧺 مجموعة شبكات",
        "keys": "🔑 مفاتيح Bitget",
        "stop": "🛑 إيقاف الكل",
        "log": "📜 السجل",
    }
    if action not in commands:
        return "الاختيار غير معروف.", MAIN_MENU
    reply = handle(commands[action], state, db, public, key)
    return reply, MAIN_MENU if action == "stop" else back


def _poll(stop_event: threading.Event, lock_connection):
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
            try:
                lock_connection.execute(text("SELECT 1"))
            except Exception:
                log.error("Telegram singleton lock connection was lost; stopping this poller")
                stop_event.set()
                return
            for update in updates:
                offset = update["update_id"] + 1
                query = update.get("callback_query")
                if query:
                    msg = query.get("message") or {}
                    chat = msg.get("chat", {})
                    actor = query.get("from", {})
                    if (str(chat.get("id")) != owner or chat.get("type") != "private"
                            or str(actor.get("id")) != owner):
                        call("answerCallbackQuery", callback_query_id=query["id"], text="غير مصرح.")
                        continue
                    call("answerCallbackQuery", callback_query_id=query["id"])
                    data = query.get("data", "")
                    try:
                        with session() as db:
                            if data.startswith("m:"):
                                reply, rows = _menu_action(data[2:], db, public, state, key)
                            else:
                                reply, rows = panel.press(data, db, public)
                                if not rows:
                                    rows = [[("⬅️ القائمة الرئيسية", "m:home")]]
                        call("editMessageText", chat_id=owner, message_id=msg["message_id"],
                             text=reply, reply_markup=markup(rows))
                    except Exception as exc:
                        log.error("Telegram callback failed (%s)", type(exc).__name__)
                        call("sendMessage", chat_id=owner,
                             text="حدث خطأ أثناء تنفيذ الطلب. راجع سجل التشغيل.",
                             reply_markup=markup())
                    continue

                msg = update.get("message") or {}
                chat = msg.get("chat", {})
                if str(chat.get("id")) != owner or chat.get("type") != "private":
                    continue
                message_text = msg.get("text") or ""
                if message_text.startswith("/start"):
                    state.clear()
                    with session() as db:
                        welcome = panel.home(db, public)
                    call("sendMessage", chat_id=owner,
                         text=welcome,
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
                call("sendMessage", chat_id=owner, text=reply,
                     reply_markup=markup([[("⬅️ القائمة الرئيسية", "m:home")]]))
        except Exception as exc:
            log.error("Telegram polling iteration failed (%s)", type(exc).__name__)
            stop_event.wait(5)


def main(stop_event: threading.Event | None = None):
    logging.basicConfig(level=logging.INFO)
    stop_event = stop_event or threading.Event()
    settings = get_settings()
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        log.warning("Telegram bot disabled: configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")
        return
    try:
        with process_lock("telegram-poller") as lock_connection:
            if lock_connection is None:
                return
            _poll(stop_event, lock_connection)
    except Exception as exc:
        log.error("Telegram poller could not acquire/maintain its singleton lock (%s)",
                  type(exc).__name__)


if __name__ == "__main__":
    main()
