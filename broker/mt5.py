"""اتصال فقط‌خواندنی به متاتریدر ۵ (ویندوز، ترمینال باز و لاگین‌شده). رمزی لازم نیست.
فقط حساب دمو. هیچ تابع سفارشی صدا زده نمی‌شود. روی ترمینال واقعی آزموده نشده است."""
import datetime as dt, os, time
from .base import Account, Position

class MT5Broker:
    def __init__(self, mt5=None, env=os.environ):
        if mt5 is None:
            import MetaTrader5 as mt5
        if not mt5.initialize(): raise RuntimeError(f"اتصال به MT5 نشد: {mt5.last_error()}")
        info = mt5.account_info()
        if info is None or info.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            raise PermissionError("فقط حساب دمو مجاز است")
        self.mt5, self.env = mt5, env

    def _offset(self, symbol):
        """اختلاف ساعت سرور با UTC (ثانیه). در تردید خطا می‌دهد."""
        if self.env.get("MT5_UTC_OFFSET_HOURS"):
            return int(float(self.env["MT5_UTC_OFFSET_HOURS"]) * 3600)
        tick = self.mt5.symbol_info_tick(symbol)
        diff = tick.time - time.time() if tick else None
        if diff is None or abs(diff - round(diff / 3600) * 3600) > 300 or not 0 <= round(diff / 3600) <= 3:
            raise RuntimeError("ساعت سرور نامعلوم (بازار بسته؟)؛ MT5_UTC_OFFSET_HOURS را تنظیم کنید")
        return round(diff / 3600) * 3600

    def candles(self, symbol, tf, n):
        if not self.mt5.symbol_select(symbol, True): raise RuntimeError(f"نماد {symbol} در MT5 نیست")
        off = self._offset(symbol)
        rates = self.mt5.copy_rates_from_pos(symbol, getattr(self.mt5, "TIMEFRAME_" + tf), 0, n)
        if rates is None: raise RuntimeError(f"کندل نرسید: {self.mt5.last_error()}")
        return [(dt.datetime.fromtimestamp(int(r["time"]) - off, dt.timezone.utc),
                 (float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]))) for r in rates]

    def spec(self, symbol):
        s = self.mt5.symbol_info(symbol)
        if s is None: raise RuntimeError(f"مشخصات {symbol} خوانده نشد")
        return {"contract_size": s.trade_contract_size, "lot_min": s.volume_min,
                "lot_step": s.volume_step, "lot_max": s.volume_max}

    def account(self):
        a = self.mt5.account_info()
        positions, orders = self.mt5.positions_get(), self.mt5.orders_get()
        if a is None or positions is None or orders is None:     # None = خطا، نه «خالی»
            raise RuntimeError("وضعیت حساب خوانده نشد")
        ps = [Position(p.symbol, "buy" if p.type == 0 else "sell",
                       p.volume * self.mt5.symbol_info(p.symbol).trade_contract_size, p.price_open, p.sl or None)
              for p in positions]
        ps += [Position("?", "buy", 0, 0, None) for _ in orders]      # سفارش در انتظار = ریسک نامعلوم
        return Account(a.balance, a.equity, a.currency, tuple(ps))
