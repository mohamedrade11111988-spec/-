# حالة المشروع (2026-12-30)

## تم إنجازه
- الإعدادات ونقطة /health (سابقاً).
- تشفير مفاتيح API، جداول credentials/grids/orders مع قيود منع تكرار الأوامر، Migration أولى.
- مخطط شبكة Geometric يراعي الرسوم والدقة والحد الأدنى للطلب.
- Dockerfile وrailway.json وملف CI.

## تم اختباره
- 7 اختبارات ناجحة محلياً (Python 3.12). توليد SQL للـ Migration (وضع offline).

## لم يُختبر
- Migration على PostgreSQL حقيقي، بناء Docker، النشر على Railway، تشغيل CI.

## أخطاء مكتشفة / مصلحة
- حُذفت مفاتيح Bitget من .env.example (تُدخل من Telegram حسب المتطلبات).
- متبقٍ: حقول bitget_* ما زالت في config.py.

## المتبقي
موصل Bitget، Order Engine، Paper Trading، Risk Engine، التحليل وإعادة التمركز، المجموعة، Telegram، Dashboard.
باقي الجداول تضاف مع وحداتها.

## نسبة الإنجاز التقديرية: 10%
لا يوجد أي تنفيذ أوامر حالياً.

## المرحلة الثانية (جزئياً)
- أضيف: موصل Bitget Spot (CCXT)، محاكي ورقي، محرك أوامر يمنع التكرار بعد إعادة التشغيل، جدول grid_levels.
- مختبر: 11 اختباراً ناجحاً (SQLite + محاكي).
- غير مختبر: الاتصال الفعلي بـ Bitget (وخاصة خطأ "الأمر غير موجود")، PostgreSQL.
- قيود معروفة: أمر ملغي بتنفيذ جزئي لا يُنشأ له بيع؛ رصيد المحاكي لا يُحفظ؛ لا يوجد Worker بعد؛ لا إعادة محاولة عند أخطاء الشبكة.
- أمر التداول الحقيقي محظور افتراضياً.
- نسبة الإنجاز التقديرية: 18%

## المرحلة الثالثة (جزئياً)
- أضيف: حدود المخاطر (أوامر مفتوحة، تعرض لكل شبكة وأوامر مفتوحة إجمالية، انحراف السعر)، Kill Switch، معالجة الشراء الجزئي الملغي، Worker ورقي، CLI.
- مختبر: 14 اختباراً ناجحاً. غير مختبر: Worker وCLI مع Bitget وPostgreSQL.
- ينقص: حد الخسارة اليومية والتراجع، تنبيهات، Worker للتداول الحقيقي. بيع ملغي يضع الشبكة needs_review.
- Railway: خدمة API بفحص /health (يُضبط من الواجهة)، وخدمة Worker بأمر `python -m app.worker` (نسخة واحدة فقط).
- نسبة الإنجاز التقديرية: 25%

## المرحلة الخامسة (جزئياً)
- أضيف: بوت Telegram عربي (إنشاء ورقي، عرض، تفاصيل، إيقاف/تشغيل، مفاتيح مشفرة)، إشعارات التنفيذ.
- مختبر: 16 اختباراً ناجحاً للمنطق. غير مختبر: الاتصال الفعلي بـ Telegram وBitget.
- ينقص: باقي القوائم، حذف المفاتيح، التقارير. حالة المحادثة لا تُحفظ بعد إعادة التشغيل.
- خدمة Railway ثالثة: `python -m app.bot` (نسخة واحدة).
- نسبة الإنجاز التقديرية: 33%

## المرحلة الثالثة (تكملة)
- أضيف: تحليل ATR/ADX/RSI/Bollinger/EMA على شموع 1h المغلقة واقتراح الحدود والمستويات (خيار «تلقائي» في البوت).
- القواعد ثابتة وليست تعلماً آلياً، ولم تُختبر تاريخياً (Backtest) ولا على بيانات Bitget الفعلية.
- ينقص: إعادة التمركز، الدعم والمقاومة، Volume Profile، دفتر الأوامر، سجل القرارات.
- نسبة الإنجاز التقديرية: 40%

## إعادة التمركز
- عند خروج السعر 2% عن النطاق: فترة تهدئة 6 ساعات وحد مرتين يومياً للعملة. تُلغى أوامر الشراء فقط،
  تبقى أوامر البيع، وتُنشأ شبكة بديلة برأس المال الحر. تعمل تلقائياً في الوضع الورقي.
- لا توجد تكلفة رسوم للإلغاء محسوبة، ولا توسيع/تضييق داخل النطاق، ولا استرجاع آلي لو فشل إنشاء البديلة (تنبيه فقط).
- مختبر على المحاكي فقط. نسبة الإنجاز التقديرية: 47%

## المرحلة الرابعة
- أضيف: مجموعة حتى 10 عملات (توزيع حسب التقلب والاتجاه والارتباط، احتياطي 10%، حد 25% للعملة)، إنشاء وإيقاف من البوت.
- مختبر ببيانات اصطناعية فقط. ينقص: السيولة والأداء التاريخي في التقييم، إعادة التوزيع، تعديل النسب يدوياً.
- حد التعرض الإجمالي في الـ Worker هو 1000 USDT.
- نسبة الإنجاز التقديرية: 54%

## المرحلة السادسة (جزئياً)
- أضيفت لوحة عربية على / برمز DASHBOARD_TOKEN: ملخص، شبكات، خط سعر مع أوامر، إيقاف. تحديث كل 15 ثانية.
- مختبر: الدخول والإيقاف (26 اختباراً). لم تُفحص بصرياً في متصفح.
- ينقص: WebSocket، شموع، الربح غير المحقق، سجل العمليات، صفحة المجموعة.
- نسبة الإنجاز التقديرية: 62%

## اختبار التكامل
- على PostgreSQL 16 محلي: Migrations (نزول وصعود)، إنشاء من البوت، Worker، إعادة تمركز، ملخص اللوحة. 27 اختباراً ناجحاً.
- خدمة API أقلعت واستجابت. السوق وTelegram في الاختبار بدائل، لا اتصال فعلي.
- اختبار التكامل يمسح قاعدة TEST_DATABASE_URL: لا تضع فيه قاعدة الإنتاج.

## حد الخسارة
- عند هبوط قيمة الشبكة 10% من رأس مالها: إلغاء الشراء وإبقاء البيع، دون بيع بسعر السوق. 28 اختباراً ناجحاً.
- قيود: النسبة ثابتة، تُحسب لكل شبكة (تبدأ من جديد بعد إعادة التمركز)، لا حد يومي للمحفظة.

## سجل العمليات
- جدول events: بدء، تنفيذ، إلغاء، إعادة تمركز، حد الخسارة، إيقاف. يظهر في البوت واللوحة. 29 اختباراً ناجحاً.
- ينقص: أخطاء API وإعادة التشغيل، وأسباب قرارات التحليل.


## مراجعة هندسية مستقلة (2026-12-31)

- أُضيف التقرير التفصيلي في `AUDIT_REPORT.md`.
- تحققنا من GitHub Actions للالتزام `3f4bb8a5b25f16bd1279357f77899320d3e3ff32`: **39 اختباراً ناجحاً** خلال 9.57 ثانية، باستخدام Python 3.12 وخدمة PostgreSQL 16.
- نتيجة CI تثبت نجاح مجموعة الاختبارات فقط؛ لا تثبت اتصالاً موثقاً بحساب Bitget أو Telegram، ولا تثبت جاهزية التداول الحقيقي.
- التحليل الحالي قائم على مؤشرات وقواعد ثابتة، وليس نموذج تعلم آلي أو نظام AI متكيف.
- Worker الحالي يشغل الشبكات الورقية فقط. موصل الأوامر يمنع التنفيذ ما لم يُفعّل صراحة، لكن دورة Live كاملة غير منفذة/غير معتمدة.
- الأداء يفترض رسوماً ثابتة 0.1%؛ يجب ربط الحساب برسوم السوق الفعلية والانزلاق والسبريد.
- القرار التشغيلي: **Paper Trading والاختبارات فقط. التداول الحقيقي غير معتمد.**
- الأولويات: محاسبة الأرصدة والأموال المحجوزة، reconciliation بعد إعادة التشغيل، حماية المحفظة ككل، اختبارات Bitget الفعلية، backtesting واقعي، ثم بناء طبقة AI مقاسة ومقيدة بمحرك المخاطر.


## تحديث هندسي وتشغيلي — 2026-12-31 (آخر تحقق)

- الالتزام الحالي: `41822b4b43d1315e1b76da4acc31ebd902768848`.
- GitHub Actions: **40 اختباراً ناجحاً، 3 تحذيرات**، Python 3.12 وPostgreSQL 16، خلال 17.29 ثانية. Run: `52935374477`.
- Railway Production: خدمة التطبيق وPostgreSQL في حالة Online، نسخة واحدة عاملة لكل خدمة، ولا توجد تحذيرات أو أعطال معلقة. Deployment: `a7643ce3-0b3c-4975-b686-502f038f00bb`.
- بنية التشغيل الفعلية: `Dockerfile` يشغّل `start.sh`، والذي يدير API وTelegram bot وPaper Worker داخل خدمة التطبيق؛ PostgreSQL خدمة منفصلة. لا توجد حالياً ثلاث خدمات Railway منفصلة كما ورد في الملاحظات التاريخية السابقة.
- أُضيفت PostgreSQL session advisory locks منفصلة للـ Telegram poller والـ paper worker. العمليات تنتظر تحرير القفل من النسخة السابقة أثناء النشر المتداخل، وتوقف العمل إذا فقدت اتصال القفل.
- سجل الإقلاع الأخير يؤكد حصول `telegram-poller` و`paper-trading-worker` على القفل، ونجاح `getMe` وبدء البوت `@tetotth_bot`. لم تظهر استجابات 409 في سجل هذا الـ deployment. لم يُنفذ بعد اختبار تفاعلي كامل برسالة وأزرار من حساب Telegram.
- أُضيف Backtesting command `اختبار BTC 370` مع السماح بمحاكاة الاتجاه الهابط داخل الاختبار فقط؛ إنشاء شبكة Spot جديدة يظل محظوراً عند الاتجاه الهابط القوي.
- أُضيف أمر تعديل الشبكة لإنشاء successor grid باستخدام رأس المال الحر فقط. تُلغى أوامر الشراء القديمة، وتظل أوامر البيع والمخزون القائم محفوظة؛ ولا يحدث نقل أصول أو تصفية تلقائية.
- أُصلح forced rebalance ليحترم طلب المستخدم الصريح، وأُصلح إنهاء الشبكة بحيث تبقى أوامر البيع القائمة قابلة للتنفيذ.
- `GET /health` يفحص عملية HTTP فقط؛ حالة البوت والعامل تُراجع حالياً من سجلات التشغيل وأقفال PostgreSQL.
- **حد التشغيل لم يتغير:** Paper Trading فقط. لا توجد موافقة أو دورة Live Trading مكتملة، ولا يُسمح بإرسال أوامر حقيقية أو استخدام Futures/Margin/Leverage/Short.
- ما زال يلزم اختبار تفاعلي حي للبوت والـ Dashboard، ثم استكمال reconciliation للأرصدة والأوامر، محاسبة الرسوم الفعلية والانزلاق، Backtesting أوسع، ومحرك AI/Portfolio الحقيقي. نجاح الاختبارات لا يعني اكتمال هذه الوظائف.


## تحديث محرك المخاطر — 2026-12-31

- آخر commit للكود المنشور: `f79e9e98d310569e171b295d08cbffcb68f8d8a3`.
- آخر CI: **43 passed, 3 warnings** خلال 16.07 ثانية. Run: `52936439943`.
- آخر Railway deployment: `2dcc0f5a-e87e-41bf-957e-c04025874b67` — `SUCCESS`. خدمة التطبيق وPostgreSQL تعملان، نسخة واحدة لكل خدمة، بلا تحذيرات أو أعطال.
- تأكد سجل الإقلاع من أن `telegram-poller` و`paper-trading-worker` انتظرا تحرير أقفال النسخة السابقة ثم حصلا على الأقفال؛ بدأ البوت `@tetotth_bot`. لا توجد سجلات 409 في هذا النشر. ما زال اختبار الرسائل والأزرار من مستخدم Telegram مطلوباً.
- إعداد حد خسارة الشبكة `loss` (5/10/15%) أصبح مطبقاً فعلياً، وكذلك حد التعرض `exposure` (500/1000/2000 USDT) في بوابة أوامر الشراء.
- حد الخسارة اليومي `daily` (3/5/10%) أصبح يُفحص كل 30 ثانية تقريباً. عند بلوغه تتحول الشبكات النشطة إلى وضع البيع فقط، تُلغى أوامر الشراء، وتظل أوامر البيع القائمة قابلة للتنفيذ.
- أضيف قفل يومي حتى بداية يوم UTC التالي؛ أي شبكة جديدة تُنشأ بعد تفعيل حد الخسارة اليومي في اليوم نفسه تُوقف أيضاً. لا يوجد بيع سوقي أو تصفية تلقائية.
- حساب حد الخسارة اليومي مبني حالياً على نموذج الأداء الورقي الذي يفترض رسوماً 0.1% لكل جانب؛ لا يزال يلزم ربط رسوم Bitget الفعلية والانزلاق السعري قبل أي تقييم مالي أدق.
- ملاحظة إعداد Railway: وصف الخدمة الحالي يعرض `builder=RAILPACK` بينما `railway.json` في المستودع يصرح بـ `DOCKERFILE`. التشغيل الحالي ناجح وسجلاته تؤكد بدء العمليات الثلاث، لكن يجب توحيد إعداد الـ builder/طريقة بدء الحاوية في مراجعة تشغيلية منفصلة.
- وضع التداول لا يزال **Paper Trading فقط**؛ لا أوامر حقيقية، ولا Futures أو Margin أو Leverage أو Short، ولا سحب.


## Dashboard control parity update (2026-12-31)
- Expanded the authenticated dashboard API with Paper Spot grid creation, per-grid stop/resume/retire, edit range/levels, forced rebalance request, and risk-limit read/update endpoints.
- Dashboard UI now exposes grid action controls, manual Paper grid creation, and risk settings; existing grid detail tables show levels and order states.
- Safety behavior preserved: stop does not cancel orders or sell assets; retire stops new buys while preserving sell orders/inventory; no Live trading or withdrawals.
- Added dashboard API regression assertions for resume, retire, and risk settings. CI: 43 passed, 3 warnings (run 52940608279).
- Railway deployment `bc473c61-e521-4e68-b0e3-ad54dedac01f` for commit `ea9a8a5e71320e689aa6729f218ae6256ea6166a` is SUCCESS; app and PostgreSQL Online, one running replica each, no active warnings/criticals.
- Remaining dashboard parity work: multi-coin portfolio creation/management, backtesting UI, secure credential-management UI, and full browser/mobile interaction verification. Do not describe these as implemented yet.

## Light dashboard, TradingView and virtual wallet update (2026-12-31)
- Reworked dashboard to a light responsive visual theme with compact activity feed and settings drawer.
- Added embedded TradingView market chart with selectable BTC/ETH/SOL/BNB symbols and timeframes. This is a third-party market display, not a Bitget execution-price guarantee.
- Added authenticated virtual Paper USDT wallet endpoints for manual deposits/withdrawals, balance and transaction history; withdrawals cannot exceed the virtual balance.
- Added persisted display preferences for fee estimate and refresh interval; fee estimate now feeds dashboard's displayed realized-profit estimate.
- Risk controls moved into the settings drawer. Paper-only scope remains unchanged.
- Important limitation: virtual wallet ledger is currently an independent demo cash ledger; it does not yet reserve/release grid capital or synchronize balances with Telegram-created grids. It never touches Bitget funds.
- CI run 52942122411: 43 passed, 3 warnings. Railway deployment a7d83e26-a6dd-4a09-abe5-bf002e2eb8fc for commit 3984437b818ee5ed846a8e220d71e68240459815 SUCCESS; app and PostgreSQL online, one replica each, no active warnings/criticals.
- Browser-level verification of TradingView iframe rendering and mobile layout remains outstanding.

## Live grid-level chart overlay update (2026-12-31)
- Replaced the isolated TradingView iframe with TradingView Lightweight Charts v4.2.2, allowing app-owned grid levels to be drawn over OHLCV candles.
- Added authenticated per-grid chart API: `/api/grids/{id}/chart?timeframe=` supports 1m/5m/15m/1h/4h/1d and returns timestamped OHLCV plus current Bitget Spot ticker price.
- Added Bitget CCXT OHLCV adapter method; selected grid renders lower/upper bounds, each buy/sell level, open order lines, and current price labels.
- Chart refreshes every 10 seconds while the selected grid remains open; timeframe selector resets the series; chart zoom is preserved during ordinary refresh.
- Added official TradingView link for the selected Bitget symbol. The link opens TradingView's own chart; custom bot levels remain overlaid in this dashboard, not automatically transferred into the user's TradingView.com account.
- CI run 52944482652: 43 passed, 3 warnings. Frontend-only final link change is commit e40b626c8ff18350a447f49f8beaae6a0062d86d and triggers a fresh CI/deployment.
- Remaining verification: browser-level visual/interaction test on mobile, and real-world confirmation that each selected Bitget symbol is available on TradingView's symbol catalog. Chart market data is sourced from Bitget via CCXT; TradingView supplies the charting library, not the market feed.

## Backtesting and multi-timeframe reposition dashboard update (2026-12-31)
- Added authenticated dashboard Backtesting endpoint and UI form for symbol, capital, timeframe (15m/1h/4h/1d), and historical candle count. It reuses the existing historical Paper engine and reports simulated P/L, return, drawdown, completed cycles, hold comparison, starting regime, and stop status.
- Added authenticated multi-timeframe grid-reposition preview for active grids. It evaluates closed-candle indicators on 1h/4h/1d (ADX, RSI, EMA trend), proposes a grid range/level count using the selected timeframe, and reports trend alignment. User approval is required before queueing a Paper-only reposition.
- Approved reposition stores the selected timeframe; the worker uses it when fetching closed candles and retains a compatibility fallback for older test market adapters.
- Added persisted default AI analysis timeframe in dashboard preferences and a dedicated Backtesting navigation entry.
- Fixed a JavaScript parse error in the dashboard detail handler: it used await inside a non-async function, preventing the dashboard script from running correctly.
- Regression tests cover dashboard Backtesting, multi-timeframe preview, timeframe approval, and unsupported timeframe rejection. CI run 52949549575: 44 passed, 3 warnings (Python 3.12 / PostgreSQL 16).
- Railway production deployment 2fb43112-33bd-4670-bfbe-e563766972b9 for commit 2bed14529896000c89483e2f365935b83e185f97: SUCCESS. App and PostgreSQL Online; one running app replica, no active warnings/criticals.
- Limitations: analysis is a deterministic quantitative indicator/confluence engine, not a trained ML model. Backtesting currently does not yet model a separately configurable slippage/spread model or intrabar execution ambiguity. Backtesting and grid reposition remain Paper-only.
- TradingView integration currently uses Lightweight Charts with Bitget OHLCV and app-owned order/level overlays. Full TradingView Advanced Charts / Trading Platform licensing is not available for personal projects; official Trading Platform is broker-licensed. No claim of full TradingView.com parity.