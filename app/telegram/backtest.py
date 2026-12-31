from decimal import Decimal, InvalidOperation

from app.strategy.backtest import backtest
from app.telegram.errors import ar


def handle_backtest(parts, public) -> str:
    """parts: ['اختبار', coin, optional capital]"""
    coin = parts[1].upper().replace("/", "").removesuffix("USDT")
    try:
        capital = Decimal(parts[2]) if len(parts) > 2 else Decimal(100)
        if not capital.is_finite() or capital <= 0:
            raise InvalidOperation
    except InvalidOperation:
        return "رأس المال غير صحيح."
    symbol = f"{coin}/USDT"
    try:
        r = backtest(public.candles(symbol, "1h", 1000), capital, public.market(symbol))
    except ValueError as exc:
        return f"تعذر الاختبار: {ar(exc)}"
    except Exception:
        return "تعذر جلب بيانات العملة."
    return (f"🧪 اختبار {symbol} على {r['candles'] // 24} يوم (شموع ساعة)\n"
            f"رأس المال: {capital} USDT | المستويات: {r['levels']}\n"
            f"النتيجة: {r['profit']:+.2f} USDT ({r['profit_pct']:+.1f}%)\n"
            f"الشراء والاحتفاظ: {r['hold_pct']:+.1f}%\n"
            f"أقصى تراجع: {r['drawdown_pct']:.1f}% | دورات: {r['cycles']}\n"
            + ("⚠️ بدأت الفترة بهبوط قوي، والنظام الحي كان سيرفض فتحها\n"
               if r["regime"] == "downtrend" else "")
            + ("🛑 وصل لحد الخسارة\n" if r["stopped"] else "")
            + "فترة واحدة بلا إعادة تمركز ولا انزلاق. الماضي لا يضمن المستقبل.")
