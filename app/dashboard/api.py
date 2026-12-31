"""Token-protected dashboard API. All controls are Paper Spot only."""
import secrets
from decimal import Decimal, InvalidOperation
from pathlib import Path
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from app.core.config import get_settings
from app.db.events import recent, log
from app.db.models import Event, Grid, GridLevel, Order, Rebalance, Setting
from app.db.session import session
from app.db.settings import get, put
from app.exchange.bitget import BitgetSpot
from app.execution.control import kill
from app.execution.engine import start
from app.strategy.grid import plan_grid
from app.strategy.analysis import indicators, suggest
from app.strategy.backtest import backtest as run_backtest
from app.execution.rebalance import locked_capital

FEE = Decimal("0.001")
router = APIRouter()

class GridCreate(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    capital: Decimal = Field(gt=0)
    lower: Decimal = Field(gt=0)
    upper: Decimal = Field(gt=0)
    levels: int = Field(ge=2, le=100)

class GridEdit(BaseModel):
    lower: Decimal = Field(gt=0)
    upper: Decimal = Field(gt=0)
    levels: int = Field(ge=2, le=100)

class RiskUpdate(BaseModel):
    loss: Decimal = Field(gt=0, le=50)
    daily: Decimal = Field(gt=0, le=50)
    exposure: Decimal = Field(gt=0, le=10000000)

class WalletChange(BaseModel):
    amount: Decimal = Field(gt=0, le=1000000000)
    note: str = Field(default="إضافة رصيد تجريبي", max_length=160)

class DisplayPreferences(BaseModel):
    fee_percent: Decimal = Field(ge=0, le=2)
    refresh_seconds: int = Field(ge=10, le=60)
    ai_timeframe: str = "1h"

class BacktestRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    capital: Decimal = Field(gt=0, le=10000000)
    timeframe: str = Field(default="1h")
    candles: int = Field(default=700, ge=300, le=2000)

class AIRebalanceRequest(BaseModel):
    timeframe: str = Field(default="1h")

def auth(authorization: str = Header("")):
    token = get_settings().dashboard_token
    if not token:
        raise HTTPException(503, "DASHBOARD_TOKEN is not set")
    expected = f"Bearer {token.get_secret_value()}"
    if not secrets.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(401)

def get_db():
    with session() as db:
        yield db

def get_public():
    return BitgetSpot()

def summary(db, grid) -> dict:
    levels = {x.level: x for x in db.scalars(select(GridLevel).where(GridLevel.grid_id == grid.id))}
    orders = db.scalars(select(Order).where(Order.grid_id == grid.id)).all()
    fee_rate = Decimal(get(db, "fee_percent", "0.1")) / Decimal("100")
    profit = sum((o.filled * o.price * (1 - fee_rate) - levels[o.level].buy_price * levels[o.level].buy_qty
                  for o in orders if o.side == "sell" and o.status == "filled" and o.level in levels), Decimal(0))
    open_orders = [o for o in orders if o.status in ("open", "pending")]
    return {
        "id": grid.id, "symbol": grid.symbol, "status": grid.status, "mode": grid.mode,
        "capital": float(grid.capital), "lower": float(grid.lower), "upper": float(grid.upper),
        "profit": float(profit), "buys": sum(o.side == "buy" for o in open_orders),
        "sells": sum(o.side == "sell" for o in open_orders),
        "orders": [{"id": o.id, "level": o.level, "side": o.side, "price": float(o.price),
                    "qty": float(o.qty), "filled": float(o.filled), "status": o.status} for o in orders[-120:]],
        "levels": [{"level": x.level, "buy_price": float(x.buy_price), "sell_price": float(x.sell_price),
                    "buy_qty": float(x.buy_qty), "sell_qty": float(x.sell_qty)}
                   for x in sorted(levels.values(), key=lambda item: item.level)],
        "level_count": len(levels), "open_orders": len(open_orders), "portfolio": grid.portfolio,
    }

@router.get("/")
def page():
    return FileResponse(Path(__file__).with_name("index.html"))

@router.get("/api/grids", dependencies=[Depends(auth)])
def grids(db=Depends(get_db)):
    return [summary(db, g) for g in db.scalars(select(Grid).where(Grid.status != "draft").order_by(Grid.id))]

@router.post("/api/grids", dependencies=[Depends(auth)])
def create_grid(payload: GridCreate, db=Depends(get_db), public=Depends(get_public)):
    symbol = payload.symbol.upper().replace("/", "").removesuffix("USDT") + "/USDT"
    if payload.lower >= payload.upper:
        raise HTTPException(422, "الحد الأعلى يجب أن يكون أكبر من الأدنى")
    try:
        plan = plan_grid(payload.capital, payload.lower, payload.upper, payload.levels, public.market(symbol))
        price = public.price(symbol)
    except (ValueError, InvalidOperation) as exc:
        raise HTTPException(422, str(exc) or "إعدادات الشبكة غير صالحة") from exc
    except Exception as exc:
        raise HTTPException(502, "تعذر التحقق من السوق والأسعار") from exc
    grid = Grid(symbol=symbol, capital=payload.capital, lower=payload.lower, upper=payload.upper,
                mode="paper", status="draft", portfolio=None)
    db.add(grid)
    db.flush()
    start(db, grid, plan, price)
    return {"ok": True, "grid_id": grid.id, "symbol": symbol, "status": grid.status}

@router.post("/api/grids/{grid_id}/stop", dependencies=[Depends(auth)])
def stop_grid(grid_id: int, db=Depends(get_db)):
    if not db.get(Grid, grid_id):
        raise HTTPException(404, "الشبكة غير موجودة")
    kill(db, grid_id=grid_id)
    return {"ok": True, "status": "stopped"}

@router.post("/api/grids/{grid_id}/resume", dependencies=[Depends(auth)])
def resume_grid(grid_id: int, db=Depends(get_db)):
    grid = db.get(Grid, grid_id)
    if not grid:
        raise HTTPException(404, "الشبكة غير موجودة")
    if grid.status not in ("stopped", "paused"):
        raise HTTPException(409, "لا يمكن استئناف الشبكة من حالتها الحالية")
    old = db.scalars(select(Rebalance).where(Rebalance.old_id == grid.id)).first()
    grid.status = "retiring" if old else "active"
    log(db, grid.id, "تشغيل")
    db.commit()
    return {"ok": True, "status": grid.status}

@router.post("/api/grids/{grid_id}/retire", dependencies=[Depends(auth)])
def retire_grid(grid_id: int, db=Depends(get_db)):
    grid = db.get(Grid, grid_id)
    if not grid or grid.status == "draft":
        raise HTTPException(404, "الشبكة غير موجودة أو غير مفعلة")
    grid.status = "retiring"
    log(db, grid.id, "إنهاء", "بيع فقط؛ لا تصفية تلقائية")
    db.commit()
    return {"ok": True, "status": "retiring", "message": "إلغاء أوامر الشراء مع إبقاء أوامر البيع والمخزون"}

@router.post("/api/grids/{grid_id}/rebalance", dependencies=[Depends(auth)])
def rebalance_grid(grid_id: int, db=Depends(get_db)):
    grid = db.get(Grid, grid_id)
    if not grid or grid.status != "active":
        raise HTTPException(409, "إعادة التموضع متاحة للشبكات النشطة فقط")
    put(db, f"force:{grid.id}", "1")
    log(db, grid.id, "طلب إعادة تمركز")
    db.commit()
    return {"ok": True, "message": "تم تسجيل طلب إعادة التموضع للعامل"}

@router.post("/api/grids/{grid_id}/edit", dependencies=[Depends(auth)])
def edit_grid(grid_id: int, payload: GridEdit, db=Depends(get_db), public=Depends(get_public)):
    grid = db.get(Grid, grid_id)
    if not grid or grid.status != "active":
        raise HTTPException(409, "تعديل الشبكة متاح للشبكات النشطة فقط")
    if payload.lower >= payload.upper:
        raise HTTPException(422, "الحد الأعلى يجب أن يكون أكبر من الأدنى")
    try:
        plan_grid(grid.capital, payload.lower, payload.upper, payload.levels, public.market(grid.symbol))
    except Exception as exc:
        raise HTTPException(422, "تعذر تطبيق النطاق أو عدد المستويات وفق قيود السوق") from exc
    put(db, f"edit:{grid.id}", f"{payload.lower}|{payload.upper}|{payload.levels}")
    log(db, grid.id, "طلب تعديل", f"{payload.lower} - {payload.upper} / {payload.levels}")
    db.commit()
    return {"ok": True, "message": "سيطبق العامل التعديل في دورته التالية؛ أوامر البيع والمخزون محفوظة"}

@router.get("/api/risk", dependencies=[Depends(auth)])
def risk_settings(db=Depends(get_db)):
    return {"loss": get(db, "loss", "10"), "daily": get(db, "daily", "5"),
            "exposure": get(db, "exposure", "1000")}

@router.post("/api/risk", dependencies=[Depends(auth)])
def update_risk(payload: RiskUpdate, db=Depends(get_db)):
    for key, value in (("loss", payload.loss), ("daily", payload.daily), ("exposure", payload.exposure)):
        put(db, key, str(value))
    return {"ok": True, "loss": str(payload.loss), "daily": str(payload.daily), "exposure": str(payload.exposure)}

@router.get("/api/grids/{grid_id}/chart", dependencies=[Depends(auth)])
def chart(grid_id: int, timeframe: str = "15m", db=Depends(get_db), public=Depends(get_public)):
    grid = db.get(Grid, grid_id)
    if not grid:
        raise HTTPException(404)
    if timeframe not in {"1m", "5m", "15m", "1h", "4h", "1d"}:
        raise HTTPException(422, "unsupported timeframe")
    try:
        candles = public.ohlcv(grid.symbol, timeframe=timeframe, limit=240)
        return {"symbol": grid.symbol, "timeframe": timeframe,
                "candles": candles, "current_price": str(public.price(grid.symbol))}
    except Exception as exc:
        raise HTTPException(502, "market data unavailable") from exc

@router.post("/api/backtest", dependencies=[Depends(auth)])
def dashboard_backtest(payload: BacktestRequest, public=Depends(get_public)):
    if payload.timeframe not in {"5m", "15m", "1h", "4h", "1d"}:
        raise HTTPException(422, "unsupported timeframe")
    symbol = payload.symbol.upper().replace("/", "").removesuffix("USDT") + "/USDT"
    try:
        market = public.market(symbol)
        candles = public.candles(symbol, timeframe=payload.timeframe, limit=payload.candles)
        result = run_backtest(candles, payload.capital, market)
        return {"symbol": symbol, "timeframe": payload.timeframe,
                "history_candles": len(candles), "result": {
                    "profit": str(result["profit"]), "profit_pct": str(result["profit_pct"]),
                    "drawdown_pct": str(result["drawdown_pct"]), "hold_pct": str(result["hold_pct"]),
                    "cycles": result["cycles"], "stopped": result["stopped"],
                    "regime": result["regime"], "levels": result["levels"],
                    "tested_candles": result["candles"]}}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "تعذر جلب بيانات السوق أو تشغيل الاختبار") from exc


@router.get("/api/grids/{grid_id}/ai-rebalance-preview", dependencies=[Depends(auth)])
def ai_rebalance_preview(grid_id: int, timeframe: str = "1h",
                         db=Depends(get_db), public=Depends(get_public)):
    allowed = {"15m", "1h", "4h", "1d"}
    if timeframe not in allowed:
        raise HTTPException(422, "unsupported timeframe")
    grid = db.get(Grid, grid_id)
    if not grid or grid.status != "active":
        raise HTTPException(409, "تحليل النقل متاح للشبكات النشطة فقط")
    free = grid.capital - locked_capital(db, grid)
    if free <= 0:
        raise HTTPException(409, "لا يوجد رأس مال حر كافٍ لإنشاء شبكة بديلة")
    try:
        market = public.market(grid.symbol)
        frames = {}
        for tf in ("1h", "4h", "1d"):
            bars = public.candles(grid.symbol, timeframe=tf, limit=240)
            ind = indicators(bars)
            trend = "ranging" if ind["adx"] <= 25 else (
                "uptrend" if ind["ema_fast"] > ind["ema_slow"] else "downtrend")
            frames[tf] = {"trend": trend, "adx": round(ind["adx"], 2),
                          "rsi": round(ind["rsi"], 2), "price": ind["price"]}
        selected = public.candles(grid.symbol, timeframe=timeframe, limit=240)
        plan = suggest(selected, free, market, allow_downtrend=True)
        aligned = sum(1 for v in frames.values() if v["trend"] == plan.regime)
        return {"grid_id": grid.id, "symbol": grid.symbol, "timeframe": timeframe,
                "free_capital": str(free), "current_price": str(public.price(grid.symbol)),
                "recommendation": {"lower": str(plan.lower), "upper": str(plan.upper),
                    "levels": plan.levels, "regime": plan.regime, "adx": round(plan.adx, 2),
                    "rsi": round(plan.rsi, 2), "trend_alignment": aligned,
                    "confidence": round(aligned / len(frames) * 100),
                    "frames": frames},
                "execution": "paper_only",
                "warning": "تحليل كمي متعدد الأطر وليس نموذج تعلم آلي؛ يلزم مراجعة التوصية قبل اعتماد النقل."}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "تعذر تحليل الأطر الزمنية") from exc


@router.post("/api/grids/{grid_id}/ai-rebalance", dependencies=[Depends(auth)])
def approve_ai_rebalance(grid_id: int, payload: AIRebalanceRequest, db=Depends(get_db)):
    if payload.timeframe not in {"15m", "1h", "4h", "1d"}:
        raise HTTPException(422, "unsupported timeframe")
    grid = db.get(Grid, grid_id)
    if not grid or grid.status != "active":
        raise HTTPException(409, "الشبكة غير نشطة")
    put(db, f"rebalance_tf:{grid.id}", payload.timeframe)
    put(db, f"force:{grid.id}", "1")
    log(db, grid.id, "اعتماد نقل AI", f"الإطار {payload.timeframe} · Paper")
    db.commit()
    return {"ok": True, "status": "queued", "timeframe": payload.timeframe,
            "message": "تم اعتماد التوصية؛ سينفذها العامل الورقي بعد إعادة التحقق من رأس المال والمخاطر."}


@router.get("/api/events", dependencies=[Depends(auth)])
def events(db=Depends(get_db)):
    return recent(db, 50)

def wallet_balance(db) -> Decimal:
    row = db.get(Setting, "paper_wallet")
    return Decimal(row.value) if row else Decimal("0")


@router.get("/api/preferences", dependencies=[Depends(auth)])
def display_preferences(db=Depends(get_db)):
    return {"fee_percent": get(db, "fee_percent", "0.1"),
            "refresh_seconds": int(get(db, "refresh_seconds", "20")),
            "ai_timeframe": get(db, "ai_timeframe", "1h"), "theme": "light"}


@router.post("/api/preferences", dependencies=[Depends(auth)])
def update_display_preferences(payload: DisplayPreferences, db=Depends(get_db)):
    if payload.ai_timeframe not in {"15m", "1h", "4h", "1d"}:
        raise HTTPException(422, "unsupported AI timeframe")
    put(db, "ai_timeframe", payload.ai_timeframe)
    put(db, "fee_percent", str(payload.fee_percent))
    put(db, "refresh_seconds", str(payload.refresh_seconds))
    return {"ok": True, "fee_percent": str(payload.fee_percent),
            "refresh_seconds": payload.refresh_seconds, "ai_timeframe": payload.ai_timeframe, "theme": "light"}


@router.get("/api/paper-wallet", dependencies=[Depends(auth)])
def paper_wallet(db=Depends(get_db)):
    rows = db.scalars(select(Event).where(Event.grid_id == 0, Event.kind.in_(("paper_deposit", "paper_withdraw")))
                      .order_by(Event.id.desc()).limit(20)).all()
    return {"balance": str(wallet_balance(db)), "currency": "USDT", "transactions": [
        {"id": x.id, "type": x.kind, "detail": x.detail, "created_at": x.created_at.isoformat() if x.created_at else None}
        for x in rows
    ]}


@router.post("/api/paper-wallet/deposit", dependencies=[Depends(auth)])
def paper_wallet_deposit(payload: WalletChange, db=Depends(get_db)):
    balance = wallet_balance(db) + payload.amount
    db.merge(Setting(key="paper_wallet", value=str(balance)))
    db.add(Event(grid_id=0, kind="paper_deposit", detail=f"+{payload.amount} USDT · {payload.note}"))
    db.commit()
    return {"ok": True, "balance": str(balance), "currency": "USDT"}


@router.post("/api/paper-wallet/withdraw", dependencies=[Depends(auth)])
def paper_wallet_withdraw(payload: WalletChange, db=Depends(get_db)):
    balance = wallet_balance(db)
    if payload.amount > balance:
        raise HTTPException(409, "الرصيد الافتراضي غير كافٍ")
    balance -= payload.amount
    db.merge(Setting(key="paper_wallet", value=str(balance)))
    db.add(Event(grid_id=0, kind="paper_withdraw", detail=f"-{payload.amount} USDT · {payload.note}"))
    db.commit()
    return {"ok": True, "balance": str(balance), "currency": "USDT"}


@router.post("/api/stop", dependencies=[Depends(auth)])
def stop(grid_id: int | None = None, db=Depends(get_db)):
    kill(db, grid_id=grid_id)
    return {"ok": True, "message": "تم إيقاف الشبكات؛ لم يتم بيع الأصول أو إلغاء الأوامر"}
