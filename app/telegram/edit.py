"""تعديل <id> <lower> <upper> <levels>: validated here, applied by the worker."""
from decimal import Decimal, InvalidOperation

from app.db.models import Grid
from app.db.settings import put
from app.execution.rebalance import locked_capital
from app.strategy.grid import plan_grid
from app.telegram.errors import ar


def handle_edit(parts, db, public) -> str:
    try:
        grid = db.get(Grid, int(parts[1]))
        lower, upper, levels = Decimal(parts[2]), Decimal(parts[3]), int(parts[4])
        if not (lower.is_finite() and upper.is_finite() and 2 <= levels <= 100):
            raise ValueError
    except (ValueError, InvalidOperation):
        return "الصيغة: تعديل 3 80000 100000 10"
    if grid is None or grid.status != "active":
        return "التعديل متاح للشبكات النشطة فقط."
    free = grid.capital - locked_capital(db, grid)
    try:
        plan_grid(free, lower, upper, levels, public.market(grid.symbol))
    except ValueError as exc:
        return f"لا يمكن التعديل (رأس المال الحر {free:.2f}): {ar(exc)}"
    except Exception:
        return "تعذر جلب بيانات السوق."
    value = f"{lower},{upper},{levels}"
    if len(value) > 40:
        return "الأرقام طويلة جداً."
    put(db, f"edit:{grid.id}", value)
    return (f"سيُطبق خلال ثوانٍ على #{grid.id}: تُلغى أوامر الشراء، ويبقى البيع، "
            f"وتُنشأ شبكة جديدة برأس المال الحر {free:.2f} USDT.")
