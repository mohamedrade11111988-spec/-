AR = {
    "not enough candles": "بيانات السعر غير كافية",
    "not enough history": "تاريخ العملة غير كافٍ",
    "strong downtrend: a new spot grid is not advised now": "هبوط قوي، لا يُنصح بشبكة جديدة الآن",
    "volatility too high": "التقلب مرتفع جداً",
    "capital too small for a profitable grid": "رأس المال أصغر من اللازم لشبكة مربحة",
    "invalid grid parameters": "إعدادات الشبكة غير صحيحة",
    "levels collapse at this price precision": "المستويات متقاربة جداً",
    "order below exchange minimum notional": "قيمة الأمر أقل من الحد الأدنى للمنصة",
    "cycle profit does not cover fees; use fewer levels": "الربح لا يغطي الرسوم، قلل المستويات",
}


def ar(exc) -> str:
    return AR.get(str(exc), str(exc))
