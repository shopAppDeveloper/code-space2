"""کندل از منبع عمومی اینترنتی + حساب کاغذی محلی. مستقل از هر برنامه‌ی دسکتاپ (بدون MT5/ترمینال).
فقط‌خواندنی: هیچ سفارشی ثبت نمی‌شود؛ حساب کاغذی فقط برای محاسبه‌ی لات/سقف‌های ریسک است.
منابع:
  twelvedata — XAU/USD و BTC/USD spot؛ نیاز به کلید رایگان در TWELVEDATA_API_KEY (محدودیت رایگان ۸۰۰ درخواست/روز؛
               پوشش XAU/USD در پلن رایگان تأییدنشده).
  yahoo      — بدون کلید؛ XAUUSD = فیوچرز طلا GC=F (با spot چند دلار فرق دارد! فقط برای آزمایش)، BTCUSD = BTC-USD؛ H4 ندارد.
روی سرویس واقعی آزموده نشده است؛ دسترسی از ایران تأییدنشده."""
import datetime as dt, json, os, urllib.parse, urllib.request
from pathlib import Path
from .base import Account

UTC = dt.timezone.utc
TD_SYMBOL = {"XAUUSD": "XAU/USD", "BTCUSD": "BTC/USD"}
TD_TF = {"M5": "5min", "M15": "15min", "M30": "30min", "H1": "1h", "H4": "4h"}
YF_SYMBOL = {"XAUUSD": "GC=F", "BTCUSD": "BTC-USD"}
YF_TF = {"M5": ("5m", "5d"), "M15": ("15m", "5d"), "M30": ("30m", "1mo"), "H1": ("60m", "1mo")}


def _http_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


class FeedBroker:
    def __init__(self, source="twelvedata", home="~/.fenefx", env=os.environ, fetch=_http_json):
        if source not in ("twelvedata", "yahoo"): raise ValueError("منبع نامعتبر")
        self.source, self.env, self.fetch = source, env, fetch
        self.account_path = Path(home).expanduser() / "paper_account.json"

    # ---- کندل ----
    def candles(self, symbol, tf, n):
        if symbol not in TD_SYMBOL: raise ValueError(f"نماد پشتیبانی‌نشده: {symbol}")
        out = self._twelvedata(symbol, tf, n) if self.source == "twelvedata" else self._yahoo(symbol, tf)
        out = sorted({t: (t, v) for t, v in out}.values())
        if not out: raise RuntimeError("کندلی نرسید")
        return out[-n:]

    def _twelvedata(self, symbol, tf, n):
        key = self.env.get("TWELVEDATA_API_KEY")
        if not key: raise RuntimeError("TWELVEDATA_API_KEY تنظیم نشده (کلید رایگان twelvedata.com؛ فقط در محیط محلی)")
        q = urllib.parse.urlencode({"symbol": TD_SYMBOL[symbol], "interval": TD_TF[tf], "outputsize": min(n, 5000),
                                    "timezone": "UTC", "order": "ASC", "apikey": key})
        d = self.fetch("https://api.twelvedata.com/time_series?" + q)
        if not isinstance(d, dict) or d.get("status") == "error" or "values" not in d:
            raise RuntimeError("خطای Twelve Data: " + str(d.get("message", d))[:150] if isinstance(d, dict) else "پاسخ نامعتبر")
        return [(dt.datetime.fromisoformat(r["datetime"]).replace(tzinfo=UTC),
                 tuple(float(r[k]) for k in ("open", "high", "low", "close"))) for r in d["values"]]

    def _yahoo(self, symbol, tf):
        if tf not in YF_TF: raise ValueError(f"Yahoo تایم‌فریم {tf} را ندارد")
        iv, rg = YF_TF[tf]
        d = self.fetch(f"https://query1.finance.yahoo.com/v8/finance/chart/{YF_SYMBOL[symbol]}?interval={iv}&range={rg}")
        try:
            res = d["chart"]["result"][0]; ts, q = res["timestamp"], res["indicators"]["quote"][0]
        except (KeyError, IndexError, TypeError):
            raise RuntimeError("پاسخ Yahoo نامعتبر")
        out = []
        for i, t in enumerate(ts):
            v = tuple(q[k][i] for k in ("open", "high", "low", "close"))
            if None in v: continue                      # کندل ناقص رد می‌شود
            out.append((dt.datetime.fromtimestamp(int(t), UTC), tuple(float(x) for x in v)))
        return out

    # ---- حساب کاغذی ----
    def account(self):
        a = json.loads(self.account_path.read_text()) if self.account_path.exists() else {}
        bal = float(a.get("balance", self.env.get("PAPER_BALANCE", 10000)))
        return Account(bal, float(a.get("equity", bal)), "USD", ())     # پوزیشن باز نداریم (فقط سیگنال)

    def spec(self, symbol):
        return None          # از config (تأییدنشده)؛ بعد از ثبت مشخصات واقعی در config
