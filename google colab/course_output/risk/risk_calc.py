"""ماشین‌حساب ریسک و نگهبان پیش‌از‌معامله (guardrail) برای دستیار FeneFX.

اصول:
- دستیار لات را هرگز از حافظه نمی‌گوید؛ همیشه از اینجا (B-03).
- مقادیر ریسک/سقف‌ها فقط از config/assistant_config.yaml خوانده می‌شود؛ هیچ عددی این‌جا سخت‌کد نشده، مگر مشخصات پیش‌فرض نماد که «تأییدنشده» است.
- گرد کردن لات همیشه به پایین است (ریسک هرگز بیشتر از هدف نمی‌شود). اگر لات کمتر از حداقل بروکر شد → معامله رد می‌شود.
- فرض: ارز سود/زیان = USD (XAUUSD، BTCUSD). برای جفت‌های دیگر باید ارزش پیپ واقعی از بروکر داده شود.
- فقط محاسبه و بررسی است؛ هیچ سفارشی ثبت نمی‌کند. وضعیت فعلی: demo_signal.
نیاز: PyYAML (فقط برای load_config)."""
from __future__ import annotations
import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "assistant_config.yaml"

# مشخصات پیش‌فرض؛ همه‌ی این‌ها باید با مشخصات واقعی بروکر (Symbol Specification در MT) جایگزین/تأیید شوند.
UNVERIFIED_DEFAULTS = {
    "XAUUSD": {"contract_size": 100, "pip_size": 0.1, "lot_step": 0.01, "lot_min": 0.01, "lot_max": 100.0},
    # BTCUSD عمداً ندارد: اندازه‌ی قرارداد و حداقل لات بین بروکرها فرق می‌کند؛ باید داده شود.
}

@dataclass(frozen=True)
class SymbolSpec:
    name: str
    contract_size: float          # واحد پایه در هر ۱ لات (XAUUSD: ۱۰۰ اونس)
    lot_step: float
    lot_min: float
    lot_max: float
    pip_size: float | None = None  # فقط برای تبدیل «پیپ» به قیمت؛ برای BTC معمولاً استفاده نمی‌شود
    verified: bool = False

    def pips_to_price(self, pips: float) -> float:
        if self.pip_size is None:
            raise ValueError(f"{self.name}: pip_size تعریف نشده؛ فاصله را مستقیم به قیمت بده")
        return pips * self.pip_size

    def pip_value_per_lot(self) -> float:
        if self.pip_size is None:
            raise ValueError(f"{self.name}: pip_size تعریف نشده")
        return self.contract_size * self.pip_size


def load_config(path: Path = CONFIG_PATH) -> dict:
    import yaml
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def spec_for(cfg: dict, name: str, broker: dict | None = None) -> SymbolSpec:
    """مشخصات نماد: ابتدا مقدار بروکر (broker)، بعد config، بعد پیش‌فرض تأییدنشده. اگر چیزی ناقص بود خطا می‌دهد (حدس نمی‌زند)."""
    base = dict(UNVERIFIED_DEFAULTS.get(name, {}))
    for s in cfg.get("symbols", []):
        if s.get("name") == name:
            for k in ("contract_size", "pip_size", "lot_step", "lot_min", "lot_max"):
                if s.get(k) is not None:
                    base[k] = s[k]
    verified = False
    if broker:
        base.update({k: v for k, v in broker.items() if v is not None}); verified = True
    missing = [k for k in ("contract_size", "lot_step", "lot_min", "lot_max") if base.get(k) is None]
    if missing:
        raise ValueError(f"{name}: مشخصات ناقص {missing}؛ از Symbol Specification بروکر بخوان و در broker بده")
    return SymbolSpec(name=name, verified=verified, **{k: base.get(k) for k in ("contract_size", "pip_size", "lot_step", "lot_min", "lot_max")})


# ---------------- امتیاز پلن و کلاس ----------------
def plan_score(flags: dict, cfg: dict) -> float:
    """flags: {'analysis': {'M30': True,...}, 'trend': {...}, 'state': {...}, 'strategy': {...}}؛ کلید نبودن = False."""
    w = cfg["plan"]["score_weights"]; total = 0.0
    for block, items in w.items():
        for k, wt in items.items():
            if flags.get(block, {}).get(k):
                total += wt
    return total


def plan_class(score: float, cfg: dict) -> str:
    """GOOD→ideal ، Normal→normal ، Risky→high_risk (کلیدهای position_risk_pct در config)."""
    t = cfg["plan"]["class_thresholds"]
    return "ideal" if score >= t["good"] else "normal" if score >= t["normal"] else "high_risk"


def class_risk_pct(cls: str, cfg: dict) -> float:
    return float(cfg["risk"]["position_risk_pct"][cls])


# ---------------- اندازه‌ی پوزیشن ----------------
def _floor_to(x: Decimal, step: Decimal) -> Decimal:
    return (x / step).to_integral_value(rounding=ROUND_FLOOR) * step


def position_size(balance: float, risk_pct: float, entry: float, stop: float, spec: SymbolSpec) -> dict:
    """لات = (balance × risk%) ÷ (contract_size × فاصله‌ی استاپ به قیمت). گرد به پایین به مضرب lot_step."""
    d = abs(Decimal(str(entry)) - Decimal(str(stop)))
    if d == 0:
        return {"ok": False, "reason": "فاصله‌ی استاپ صفر است", "lot": 0.0}
    risk_usd = Decimal(str(balance)) * Decimal(str(risk_pct)) / Decimal(100)
    per_lot = Decimal(str(spec.contract_size)) * d            # زیان در صورت خوردن استاپ برای ۱ لات
    raw = risk_usd / per_lot
    step = Decimal(str(spec.lot_step)); lot = _floor_to(raw, step)
    note = None
    if lot < Decimal(str(spec.lot_min)):
        return {"ok": False, "reason": f"لات محاسبه‌شده ({raw:.4f}) کمتر از حداقل بروکر ({spec.lot_min}) است؛ ریسک رعایت‌شدنی نیست. استاپ را کوچک‌تر/حساب را بزرگ‌تر کن یا معامله نکن",
                "lot": 0.0, "lot_raw": float(raw), "stop_distance": float(d), "risk_usd_target": float(risk_usd)}
    if lot > Decimal(str(spec.lot_max)):
        lot = Decimal(str(spec.lot_max)); note = "لات به حداکثر بروکر محدود شد"
    actual = lot * per_lot
    return {"ok": True, "lot": float(lot), "lot_raw": float(raw), "stop_distance": float(d),
            "risk_usd_target": float(risk_usd), "risk_usd_actual": float(actual),
            "risk_pct_actual": float(actual / Decimal(str(balance)) * 100), "note": note,
            "spec_verified": spec.verified}


def rr(entry: float, stop: float, tp: float) -> float:
    d = abs(entry - stop)
    return abs(tp - entry) / d if d else 0.0


# ---------------- نگهبان پیش‌از‌معامله ----------------
def in_first_year(cfg: dict, today: dt.date | None = None) -> bool:
    e = cfg["experience"]
    if e.get("status") != "started" or not e.get("trading_start_date"):
        return True
    start = e["trading_start_date"]
    start = start if isinstance(start, dt.date) else dt.date.fromisoformat(str(start))
    today = today or dt.date.today()
    return (today.year - start.year) * 12 + (today.month - start.month) < e["counter_trend_ban_months"]


def pre_trade_check(trade: dict, state: dict, cfg: dict, today: dt.date | None = None) -> dict:
    """نگهبان سخت. trade: symbol,direction('buy'|'sell'),entry,stop,tp1,risk_pct,counter_trend,journal_row_ready,news_blackout.
    state: equity, day_start_equity, week_start_equity, peak_equity, open_positions[{risk_pct}]
    خروجی: allowed (فقط اگر هیچ violation نباشد)، violations، warnings."""
    r = cfg["risk"]; lim = r["limits"]; v, w = [], []
    e, s, t1, dirn = trade.get("entry"), trade.get("stop"), trade.get("tp1"), trade.get("direction")
    if s is None: v.append("استاپ ندارد (B-02: همیشه استاپ)")
    elif e is not None and ((dirn == "buy" and s >= e) or (dirn == "sell" and s <= e)):
        v.append("استاپ سمت اشتباه است")
    if t1 is None: v.append("TP1 تعریف نشده؛ RR قابل‌محاسبه نیست")
    elif s is not None and rr(e, s, t1) < r["min_rr_tp1"]:
        v.append(f"RR تا TP1 = {rr(e, s, t1):.2f} کمتر از حداقل {r['min_rr_tp1']}")
    rp = trade.get("risk_pct")
    if rp is None: v.append("درصد ریسک مشخص نیست")
    elif rp > r["absolute_cap_pct"]: v.append(f"ریسک {rp}٪ بیشتر از سقف مطلق {r['absolute_cap_pct']}٪")
    first_year = in_first_year(cfg, today)
    max_open = cfg["experience"]["max_open_positions_year_one"] if first_year else r["max_open_positions"]
    if len(state.get("open_positions", [])) >= max_open:
        v.append(f"تعداد پوزیشن باز به سقف {max_open} رسیده")
    if first_year and trade.get("counter_trend"):
        v.append("سال اول: معامله‌ی خلاف روند ممنوع (RULEBOOK_E ردیف ۱)")
    if cfg.get("journal", {}).get("required") and not trade.get("journal_row_ready"):
        v.append("ردیف ژورنال پیش از ورود پر نشده")
    if trade.get("news_blackout"):
        v.append("در بازه‌ی خبر/تغییر سشن (A-31)")
    eq, d0, w0, pk = (state.get(k) for k in ("equity", "day_start_equity", "week_start_equity", "peak_equity"))
    if None not in (eq, d0):
        loss = (d0 - eq) / d0 * 100
        if loss >= lim["daily_pct"]: v.append(f"سقف قطعی ضرر روزانه {lim['daily_pct']}٪ رسیده ({loss:.2f}٪)")
        elif loss >= lim.get("daily_warn_pct", 4): w.append(f"هشدار توقف: ضرر روزانه {loss:.2f}٪ (از {lim.get('daily_warn_pct', 4)}٪ پای سیستم نمان)")
    if None not in (eq, w0) and (w0 - eq) / w0 * 100 >= lim["weekly_pct"]:
        v.append(f"سقف ضرر هفتگی {lim['weekly_pct']}٪ رسیده")
    if None not in (eq, pk) and (pk - eq) / pk * 100 >= lim["drawdown_pct"]:
        v.append(f"دراودان {lim['drawdown_pct']}٪ رسیده")
    i0 = state.get("initial_equity"); cap = lim.get("lifetime_loss_pct")
    if cap is not None:
        if i0 is None: w.append("initial_equity (سرمایه‌ی اولیه) داده نشده؛ سقف ۲۰٪ کل دوران بررسی نشد")
        elif eq is not None and (i0 - eq) / i0 * 100 >= cap:
            v.append(f"سقف ضرر کل دوران معامله‌گری {cap}٪ از سرمایه‌ی اولیه رسیده؛ توقف کامل و بازنگری")
    total = sum(p.get("risk_pct", 0) for p in state.get("open_positions", [])) + (rp or 0)
    if total > 0: w.append(f"ریسک کل باز پس از این معامله (همه‌ی نمادها): {total:.2f}٪")
    mode = cfg.get("run", {}).get("mode")
    return {"allowed": not v, "violations": v, "warnings": w, "mode": mode,
            "note": "demo_signal: فقط سیگنال؛ سفارشی ثبت نمی‌شود" if mode == "demo_signal" else None}


if __name__ == "__main__":
    cfg = load_config(); sp = spec_for(cfg, "XAUUSD")
    print("مثال ۱ (۲۰۰۰$، ۱٪، ۲۰ پیپ):", position_size(2000, 1.0, 1900.0, 1898.0, sp))
    print("مثال ۲ (۲۵۰۰$، ۰٫۵٪، ۳۰ پیپ):", position_size(2500, 0.5, 1900.0, 1897.0, sp))
