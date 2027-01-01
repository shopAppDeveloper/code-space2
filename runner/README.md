# runner — فقط سیگنال (بدون ثبت سفارش)

## اجرا
```
pip install -r requirements.txt
python -m runner.runner --broker replay --csv candles.csv --home ~/.fenefx
python -m runner.runner --broker ctrader --symbol XAUUSD --tf M15 --home ~/.fenefx
python -m unittest runner.test_runner
```

## مستقل از برنامه‌ی دسکتاپ (پیشنهادی): `--broker feed`
کندل از اینترنت، حساب کاغذی محلی؛ نیازی به MT5/cTrader نیست. فقط سیگنال (ثبت سفارش ندارد).
```
set TWELVEDATA_API_KEY=کلید_رایگان        (ویندوز؛ در لینوکس/مک: export)
python -m runner.runner --broker feed --source twelvedata --symbol XAUUSD --tf M15 --once
python -m runner.runner --broker feed --source yahoo --symbol BTCUSD --tf M15 --once   # بدون کلید
```
- `twelvedata`: XAU/USD و BTC/USD spot؛ کلید رایگان از twelvedata.com (۸۰۰ درخواست در روز؛ پوشش XAU/USD در پلن رایگان تأییدنشده). کلید فقط در محیط محلی، نه ریپو.
- `yahoo`: بدون کلید؛ XAUUSD = فیوچرز طلا GC=F (با spot فرق دارد؛ فقط آزمایش) و H4 ندارد.
- حساب کاغذی: `~/.fenefx/paper_account.json` (`{"balance": 10000}`) یا متغیر `PAPER_BALANCE`؛ پیش‌فرض ۱۰٬۰۰۰ دلار.
- روی سرویس واقعی و از ایران آزموده نشده؛ در خطا سیگنالی داده نمی‌شود.

## متاتریدر ۵ (ویندوز)
ترمینال باز و لاگین به حساب **دمو** باشد (برای فقط‌خواندن بهتر است با رمز Investor وارد شوید). رمز در کد یا ریپو لازم نیست.
```
python -m runner.runner --broker mt5 --symbol XAUUSD --tf M15
python -m runner.scan --broker mt5
```
`news.example.json` را به `~/.fenefx/news.json` کپی کنید و خبرهای مهم هفته را با `covered_until` درست وارد کنید.

## ترتیب تصمیم
کندل بسته‌شده → `engine` (شکست سه‌شرطی) → لات → محافظ ریسک → **فقط در صورت قبولی** وتوی مدل (`opencode run`) → ژورنال.

## تنظیم
- cTrader (دمو): متغیرهای محیطی `CTRADER_CLIENT_ID`، `CTRADER_CLIENT_SECRET`، `CTRADER_ACCESS_TOKEN`، `CTRADER_ACCOUNT_ID`. در ریپو یا چت نگذارید.
- `~/.fenefx/news.json`: `{"covered_until": "2027-01-08T23:59:00Z", "events": ["2027-01-08T13:30:00Z"]}`. بدون آن یا کهنه بودن = خاموشی کامل.
- CSV آزمایشی: ستون‌های `time,open,high,low,close` (ISO، UTC) خروجی `dukascopy-node` (`timestamp`)، یا خروجی MT5 (زمان سرور را UTC فرض می‌کند).

## محدودیت‌ها
- اتصال cTrader و دستور OpenCode (و کلیدهای `permission` در `opencode.json`) **روی سرویس واقعی آزموده نشده‌اند**. پیش از استفاده بررسی شوند.
- توکن cTrader خودکار تازه نمی‌شود.
- فقط ستاپ شکست. رنج، خلاف اسپایک، ۴۰ دقیقه‌ی اول سشن و اسپرد بررسی نمی‌شوند.
- کلاس پوزیشن همیشه `high_risk` (۰٫۵٪). استاپ ۳ پیپ پشت گره‌ی مینور؛ تارگت برابر عمق آخرین سقف و کف ماژور (برداشت Claude از A-28).
- در اولین اجرا، سرمایه‌ی اولیه و ابتدای روز از همان لحظه برداشته می‌شود.
- سازنده‌ی این کد Claude (چت اصلی) است؛ **بازبینی مستقل لازم است**.
