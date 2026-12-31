"""Inline-button control panel. Returns (text, rows of (label, callback_data))."""
from sqlalchemy import select

from app.db.events import log
from app.db.settings import get, put
from app.db.models import Grid, Rebalance
from app.execution.control import kill
from app.performance import performance

BUTTON = "🎛 إدارة الشبكات"
RISK = "⚙️ المخاطر"
SUMMARY = "🏠 الملخص"
TEST = "🧪 اختبار"
CHOICES = {"loss": ("5", "10", "15"), "exposure": ("500", "1000", "2000"),
           "daily": ("3", "5", "10")}
STATUS = {"active": "🟢 تعمل", "stopped": "🔴 متوقفة", "paused": "🟡 معلقة",
          "retiring": "⚪ بيع فقط", "needs_review": "⚠️ تحتاج مراجعة"}
BACK = [("⬅️ رجوع", "list")]


def grid_list(db):
    grids = db.scalars(select(Grid).where(Grid.status != "draft").order_by(Grid.id)).all()
    rows = [[(f"{STATUS.get(g.status, g.status).split()[0]} #{g.id} {g.symbol}", f"g:{g.id}")]
            for g in grids]
    return ("اختر شبكة:" if rows else "لا توجد شبكات."), rows


def view(db, public, grid_id: int):
    try:
        row = next((r for r in performance(db, public.price) if r["grid"].id == grid_id), None)
    except Exception:
        return "تعذر جلب الأسعار، حاول بعد قليل.", [[("🔄 إعادة", f"g:{grid_id}")], BACK]
    if row is None:
        return "الشبكة غير موجودة.", [BACK]
    g = row["grid"]
    buys = sum(o.side == "buy" for o in row["open"])
    text = (f"#{g.id} {g.symbol} | {STATUS.get(g.status, g.status)}\n"
            f"السعر: {row['price']:f}\nالنطاق: {g.lower:.6g} - {g.upper:.6g}\n"
            f"رأس المال: {g.capital:.2f} USDT\n"
            f"محقق: {row['realized']:+.3f} | عائم: {row['floating']:+.3f}\n"
            f"شراء مفتوح: {buys} | بيع مفتوح: {len(row['open']) - buys}\n"
            f"دورات مكتملة: {row['cycles']}")
    actions = [("🔄 تحديث", f"g:{g.id}")]
    if g.status in ("active", "paused"):
        actions.append(("⏸ إيقاف", f"stop:{g.id}"))
    if g.status in ("stopped", "paused"):
        actions.append(("▶️ تشغيل", f"run:{g.id}"))
    rows = [actions]
    if g.status == "active":
        rows.append([("🔁 إعادة تمركز", f"move:{g.id}"), ("✏️ تعديل", f"edit:{g.id}")])
    if g.status in ("active", "paused", "stopped"):
        rows.append([("🏁 إنهاء (بيع فقط)", f"end:{g.id}")])
    return text, rows + [BACK]


def resume(db, grid) -> bool:
    if grid.status not in ("stopped", "paused"):
        return False
    old = db.scalars(select(Rebalance).where(Rebalance.old_id == grid.id)).first()
    grid.status = "retiring" if old else "active"
    log(db, grid.id, "تشغيل")
    db.commit()
    return True


def risk_menu(db):
    loss, exposure = get(db, "loss", "10"), get(db, "exposure", "1000")
    rows = [[(("✅ " if v == loss else "") + f"خسارة {v}%", f"loss:{v}") for v in CHOICES["loss"]],
            [(("✅ " if v == exposure else "") + f"{v}$", f"exposure:{v}")
             for v in CHOICES["exposure"]]]
    daily = get(db, "daily", "5")
    rows.append([(("✅ " if v == daily else "") + f"يومي {v}%", f"daily:{v}")
                 for v in CHOICES["daily"]])
    return (f"⚙️ إدارة المخاطر\nحد الخسارة لكل شبكة: {loss}%\n"
            f"حد الخسارة اليومي للمحفظة: {daily}%\n"
            f"أقصى تعرض إجمالي: {exposure} USDT"), rows


def summary(db, public) -> str:
    try:
        rows = performance(db, public.price)
    except Exception:
        return "تعذر جلب الأسعار، حاول بعد قليل."
    active = [r for r in rows if r["grid"].status == "active"]
    realized = sum(r["realized"] for r in rows)
    floating = sum(r["floating"] for r in rows)
    return (f"🏠 الملخص (ورقي)\nشبكات نشطة: {len(active)} من {len(rows)}\n"
            f"رأس المال النشط: {sum(r['grid'].capital for r in active):.2f} USDT\n"
            f"الربح المحقق: {realized:+.3f}\nالعائم: {floating:+.3f}\n"
            f"الصافي: {realized + floating:+.3f}\n"
            f"أوامر مفتوحة: {sum(len(r['open']) for r in rows)}\n"
            f"دورات مكتملة: {sum(r['cycles'] for r in rows)}")


def press(data: str, db, public):
    action, _, number = data.partition(":")
    if action in CHOICES:
        if number in CHOICES[action]:
            put(db, action, number)
        return risk_menu(db)
    grid = db.get(Grid, int(number)) if number.isdigit() else None
    if grid is None:
        return grid_list(db)
    if action == "stop":
        kill(db, grid_id=grid.id)
    elif action == "run":
        resume(db, grid)
    elif action == "move" and grid.status == "active":
        put(db, f"force:{grid.id}", "1")
        text, rows = view(db, public, grid.id)
        return text + "\n\n⏳ طُلبت إعادة التمركز، ستصلك النتيجة.", rows
    elif action == "edit":
        return (f"أرسل: تعديل {grid.id} ثم الحد الأدنى والأعلى وعدد المستويات\n"
                f"الحالي: {grid.lower:.6g} - {grid.upper:.6g}\n"
                f"مثال: تعديل {grid.id} {grid.lower:.6g} {grid.upper:.6g} 8",
                [[("⬅️ رجوع", f"g:{grid.id}")]])
    elif action == "end":
        return ("إلغاء أوامر الشراء وإبقاء البيع. لا يمكن التراجع. متأكد؟",
                [[("✅ نعم، أنهِ", f"end!:{grid.id}")], [("إلغاء", f"g:{grid.id}")]])
    elif action == "end!" and grid.status != "draft":
        grid.status = "retiring"  # the worker cancels the buy orders
        log(db, grid.id, "إنهاء", "بيع فقط")
        db.commit()
    return view(db, public, grid.id)
