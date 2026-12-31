"""Arabic command logic, independent of the Telegram transport."""
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from app.core.crypto import encrypt
from app.db.events import recent
from app.db.models import Credential, Grid, Order, Rebalance
from app.db.settings import put
from app.execution.control import kill
from app.execution.engine import start
from app.strategy.analysis import suggest
from app.strategy.backtest import backtest
from app.telegram.panel import summary
from app.strategy.grid import plan_grid
from app.telegram.group import BUTTON, handle_group

MENU = ["📊 الشبكات", "➕ شبكة ورقية", "🛑 إيقاف الكل", "🔑 مفاتيح Bitget", BUTTON, "📜 السجل"]
HELP = "اختر من القائمة، أو أرسل: تفاصيل 1 ، إيقاف 1 ، تشغيل 1 ، إلغاء"
ASK = {
    "symbol": "العملة؟ مثال: BTCUSDT",
    "capital": "رأس المال بالـ USDT؟",
    "lower": "الحد الأدنى للسعر؟ (أو أرسل: تلقائي)",
    "upper": "الحد الأعلى للسعر؟",
    "levels": "عدد المستويات؟",
    "bitget_key": "أرسل API Key (صلاحيات قراءة وتداول Spot فقط، بدون سحب).",
    "bitget_secret": "أرسل API Secret.",
    "bitget_passphrase": "أرسل Passphrase.",
}
CREATE = ["symbol", "capital", "lower", "upper", "levels"]
KEYS = ["bitget_key", "bitget_secret", "bitget_passphrase"]


def is_secret_step(state) -> bool:
    return bool(state.get("steps")) and state["steps"][0] in KEYS


def handle(text, state, db, public, key) -> str:
    text = text.strip()
    if text in ("إلغاء", "/cancel", "/start", *MENU):
        state.clear()
    if text == "🏠 الملخص":
        return summary(db, public)

    if text.startswith("اختبار "):
        parts = text.split()
        if len(parts) != 3:
            return "الصيغة: اختبار BTC 370"
        try:
            symbol = parts[1].upper().replace("/", "").removesuffix("USDT") + "/USDT"
            capital = Decimal(parts[2])
            if not capital.is_finite() or capital <= 0:
                raise InvalidOperation
            candles = public.candles(symbol, "1h", 800)
            result = backtest(candles, capital, public.market(symbol))
        except (InvalidOperation, ValueError) as exc:
            return f"تعذر الاختبار: {str(exc) or 'تحقق من الرمز ورأس المال والبيانات'}"
        except Exception:
            return "تعذر جلب بيانات السوق أو إكمال الاختبار."
        regime = "هبوط قوي — نتيجة الاختبار تحذيرية" if result["regime"] == "downtrend" else result["regime"]
        return (f"🧪 النتيجة الورقية التاريخية لـ {symbol}\n"
                f"النظام: {regime}\n"
                f"الدورات: {result['cycles']} | مستويات: {result['levels']}\n"
                f"الربح/الخسارة: {result['profit']:+.4f} USDT ({result['profit_pct']:+.2f}%)\n"
                f"أقصى تراجع: {result['drawdown_pct']:.2f}% | إيقاف حماية: {'نعم' if result['stopped'] else 'لا'}\n"
                "النتيجة تاريخية افتراضية وليست ضماناً للأداء المستقبلي.")

    if text.startswith("تعديل "):
        parts = text.split()
        if len(parts) != 5 or not parts[1].isdigit():
            return "الصيغة: تعديل رقم_الشبكة الحد_الأدنى الحد_الأعلى عدد_المستويات"
        grid = db.get(Grid, int(parts[1]))
        if grid is None or grid.status != "active":
            return "لا يمكن تعديل شبكة غير موجودة أو غير نشطة."
        try:
            lower, upper = Decimal(parts[2]), Decimal(parts[3])
            levels = int(parts[4])
            if not lower.is_finite() or not upper.is_finite():
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            return "الصيغة: تعديل رقم_الشبكة الحد_الأدنى الحد_الأعلى عدد_المستويات"
        try:
            plan_grid(grid.capital, lower, upper, levels, public.market(grid.symbol))
        except Exception:
            return "لا يمكن تطبيق النطاق أو عدد المستويات بهذه السيولة ودقة السوق."
        put(db, f"edit:{grid.id}", f"{lower}|{upper}|{levels}")
        return (f"سيُطبق التعديل على الشبكة #{grid.id} في دورة العامل التالية. "
                "سيتم إلغاء أوامر الشراء فقط والإبقاء على أوامر البيع والمخزون.")

    reply = handle_group(text, state, db, public)
    if reply is not None:
        return reply
    if text == MENU[5]:
        return "\n".join(recent(db)) or "السجل فارغ."
    if text == MENU[0]:
        rows = db.scalars(select(Grid).order_by(Grid.id)).all()
        return "\n".join(f"#{g.id} {g.symbol} | {g.status} | {g.capital:.2f} USDT"
                         + (f" | مجموعة {g.portfolio}" if g.portfolio else "")
                         for g in rows) or "لا توجد شبكات."
    if text == MENU[1]:
        state.update(steps=list(CREATE), data={})
        return ASK["symbol"]
    if text == MENU[2]:
        kill(db)
        return "تم إيقاف إنشاء الأوامر في جميع الشبكات. لم يُلغ أي أمر ولم يُبع شيء."
    if text == MENU[3]:
        if not key:
            return "أضف ENCRYPTION_KEY في Railway أولاً."
        state.update(steps=list(KEYS), data={})
        return ASK["bitget_key"]

    if state.get("steps"):
        step = state["steps"][0]
        value = text
        note = ""
        auto = step == "lower" and text == "تلقائي"
        if auto:
            d = state["data"]
            try:
                s = suggest(public.candles(d["symbol"]), d["capital"],
                            public.market(d["symbol"]))
            except Exception as exc:
                state.clear()
                reason = str(exc) if isinstance(exc, ValueError) else "تعذر جلب بيانات السوق"
                return f"لا أقترح شبكة: {reason}"
            d.update(lower=s.lower, upper=s.upper, levels=Decimal(s.levels))
            state["steps"], step = [], "levels"
            note = f"تحليل 1h: {s.regime} | ADX {s.adx:.0f} | RSI {s.rsi:.0f}\n"
            if s.rsi > 70:
                note += "تنبيه: العملة في تشبع شرائي.\n"
        if not auto and step in ("capital", "lower", "upper", "levels"):
            try:
                value = Decimal(text)
                if not value.is_finite() or value <= 0:
                    raise InvalidOperation
            except InvalidOperation:
                return "أرسل رقماً موجباً."
        if step == "symbol":
            coin = text.upper().replace("/", "").removesuffix("USDT")
            value = f"{coin}/USDT"
        if step in KEYS:
            row = db.scalars(select(Credential).where(Credential.name == step)).first()
            row = row or Credential(name=step)
            row.ciphertext = encrypt(text, key)
            db.add(row)
            db.commit()
        elif not auto:
            state["data"][step] = value
        if not auto:
            state["steps"].pop(0)
        if state["steps"]:
            return ASK[state["steps"][0]]
        if step in KEYS:
            state.clear()
            return "حُفظت المفاتيح مشفرة. التداول الحقيقي غير مفعل."
        d = state["data"]
        try:
            plan = plan_grid(d["capital"], d["lower"], d["upper"], int(d["levels"]),
                             public.market(d["symbol"]))
        except Exception as exc:
            state.clear()
            reason = str(exc) if isinstance(exc, ValueError) else "تعذر جلب بيانات السوق"
            return f"لا يمكن إنشاء الشبكة: {reason}"
        state["plan"] = plan
        profits = [c.net_profit for c in plan]
        return (note + f"{d['symbol']} | {len(plan)} مستويات | {d['lower']} - {d['upper']}\n"
                f"ربح الدورة بعد الرسوم: {min(profits):.4f} - {max(profits):.4f} USDT\n"
                "أرسل «نعم» للتشغيل الورقي أو «إلغاء».")

    if state.get("plan") and text == "نعم":
        d, plan = state["data"], state["plan"]
        price = public.price(d["symbol"])
        grid = Grid(symbol=d["symbol"], capital=d["capital"], lower=d["lower"], upper=d["upper"])
        db.add(grid)
        db.flush()
        start(db, grid, plan, price)
        state.clear()
        return f"بدأت الشبكة الورقية #{grid.id}. السعر الحالي {price}."

    parts = text.split()
    if len(parts) == 2 and parts[1].isdigit():
        command, grid = parts[0], db.get(Grid, int(parts[1]))
        if grid is None:
            return "الشبكة غير موجودة."
        if command == "إيقاف":
            kill(db, grid_id=grid.id)
            return f"أوقفت #{grid.id}."
        if command == "تشغيل" and grid.status in ("stopped", "paused"):
            old = db.scalars(select(Rebalance).where(Rebalance.old_id == grid.id)).first()
            grid.status = "retiring" if old else "active"
            db.commit()
            return f"شُغلت #{grid.id}."
        if command == "تفاصيل":
            orders = db.scalars(select(Order).where(Order.grid_id == grid.id)).all()

            def count(side, status):
                return sum(o.side == side and o.status == status for o in orders)

            return (f"#{grid.id} {grid.symbol} ({grid.status})\n"
                    f"شراء مفتوح: {count('buy', 'open')}\nبيع مفتوح: {count('sell', 'open')}\n"
                    f"دورات مكتملة: {count('sell', 'filled')}")
    return HELP
