from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select

from app.db.models import Grid
from app.execution.control import kill
from app.execution.engine import start
from app.strategy.portfolio import DEFAULT_COINS, allocate

BUTTON = "🧺 مجموعة شبكات"


def handle_group(text, state, db, public) -> str | None:
    """Returns None when the message is not about portfolios."""
    if text == BUTTON:
        state.clear()
        state["group_step"] = "capital"
        return "إجمالي رأس مال المجموعة بالـ USDT؟"
    parts = text.split()
    if len(parts) == 3 and parts[:2] == ["إيقاف", "المجموعة"] and parts[2].isdigit():
        ids = db.scalars(select(Grid.id).where(Grid.portfolio == int(parts[2]))).all()
        for grid_id in ids:
            kill(db, grid_id=grid_id)
        return f"أوقفت {len(ids)} شبكات." if ids else "المجموعة غير موجودة."
    step = state.get("group_step")
    if step == "capital":
        try:
            capital = Decimal(text)
            if not capital.is_finite() or capital <= 0:
                raise InvalidOperation
        except InvalidOperation:
            return "أرسل رقماً موجباً."
        state.update(group_step="coins", capital=capital)
        return "أرسل العملات مفصولة بمسافة (حتى 10)، أو: اقتراح"
    if step == "coins":
        names = DEFAULT_COINS if text == "اقتراح" else text.upper().split()
        names = list(dict.fromkeys(n.replace("/", "").removesuffix("USDT") for n in names))
        if not 0 < len(names) <= 10:
            return "من 1 إلى 10 عملات."
        data, missing = {}, []
        for name in names:
            symbol = f"{name}/USDT"
            try:
                data[symbol] = (public.candles(symbol), public.market(symbol))
            except Exception:
                missing.append(name)
        try:
            result, skipped = allocate(state["capital"], data)
        except ValueError:
            result, skipped = [], {}
        if not result:
            state.clear()
            return "لا توجد عملة مناسبة حالياً بهذا المبلغ."
        state.update(group_step="confirm", allocations=result)
        lines = [f"{a.symbol}: {a.capital} USDT | {len(a.plan)} مستويات" for a in result]
        excluded = [s.split("/")[0] for s in skipped] + missing
        if excluded:
            lines.append("استُبعدت: " + "، ".join(excluded))
        lines.append(f"نقد غير مخصص: {state['capital'] - sum(a.capital for a in result)} USDT")
        return "\n".join(lines + ["أرسل «نعم» للتشغيل الورقي أو «إلغاء»."])
    if step == "confirm" and text == "نعم":
        prices = {a.symbol: public.price(a.symbol) for a in state["allocations"]}
        number = (db.scalar(select(func.max(Grid.portfolio))) or 0) + 1
        for a in state["allocations"]:
            grid = Grid(symbol=a.symbol, capital=a.capital, lower=a.lower, upper=a.upper,
                        portfolio=number)
            db.add(grid)
            db.flush()
            start(db, grid, a.plan, prices[a.symbol])
        state.clear()
        return f"بدأت المجموعة {number}. للإيقاف أرسل: إيقاف المجموعة {number}"
    return None
