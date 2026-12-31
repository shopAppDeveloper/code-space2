"""بروکر آزمایشی از روی CSV (خروجی MT5 یا ستون‌های time,open,high,low,close)."""
import csv, datetime as dt, json
from pathlib import Path
from .base import Account, Position

class ReplayBroker:
    def __init__(self, csv_path, account_path=None, spec=None):
        self.csv_path, self.account_path, self._spec = Path(csv_path), account_path, spec

    def candles(self, symbol, tf, n):
        text = self.csv_path.read_text(encoding="utf-8-sig")
        delim = "\t" if "\t" in text.splitlines()[0] else ","
        out = []
        for row in csv.DictReader(text.splitlines(), delimiter=delim):
            r = {k.strip("<> ").lower(): v for k, v in row.items()}
            if "timestamp" in r and r["timestamp"].isdigit():      # dukascopy-node: میلی‌ثانیه‌ی UTC
                t = dt.datetime.fromtimestamp(int(r["timestamp"]) / 1000, dt.timezone.utc)
            else:
                stamp = f"{r['date']} {r['time']}" if "date" in r else r["time"]
                t = dt.datetime.fromisoformat(stamp.replace(".", "-"))
            out.append((t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc),
                        tuple(float(r[k]) for k in ("open", "high", "low", "close"))))
        return out[-n:]

    def account(self):
        a = json.loads(Path(self.account_path).read_text()) if self.account_path else {}
        ps = tuple(Position(**p) for p in a.get("positions", []))
        return Account(a.get("balance", 1000.0), a.get("equity", a.get("balance", 1000.0)), "USD", ps)

    def spec(self, symbol):
        return self._spec          # None = از config (تأییدنشده)
