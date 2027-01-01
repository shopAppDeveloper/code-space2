"""ساخت قطعی ورودی‌های نگهبان ریسک. مدل زبانی هیچ‌یک از این مقادیر را نمی‌سازد و نمی‌تواند تغییرشان دهد.
- فیلدهای معامله فقط از ستاپ `engine` (whitelist) و خبر/ژورنال از کد می‌آیند.
- journal_row_ready فقط پس از نوشتن و خواندن‌دوباره‌ی ردیف «pending» روی دیسک True می‌شود (نه صرفاً writable بودن فایل)."""
import json, os
from pathlib import Path

ENGINE_FIELDS = ("direction", "entry", "stop", "tp1", "counter_trend")


def write_pending(journal: Path, record: dict) -> bool:
    """ردیف را اضافه و fsync می‌کند؛ True فقط اگر آخرین خط فایل همان ردیف باشد. هر خطا = False."""
    try:
        line = json.dumps({**record, "status": "pending"}, ensure_ascii=False)
        journal = Path(journal); journal.parent.mkdir(parents=True, exist_ok=True)
        with journal.open("a", encoding="utf-8") as f:
            f.write(line + "\n"); f.flush(); os.fsync(f.fileno())
        return journal.read_text(encoding="utf-8").splitlines()[-1] == line
    except (OSError, IndexError, ValueError, TypeError):
        return False


def build_trade(symbol: str, setup: dict, risk_pct: float, plan_class: str, journal_ready: bool, news_blackout: bool) -> dict:
    """فقط کلیدهای ENGINE_FIELDS از setup برداشته می‌شود؛ هر کلید دیگر (از جمله خروجی مدل) نادیده است."""
    missing = [k for k in ENGINE_FIELDS if k not in setup]
    if missing: raise ValueError(f"ستاپ ناقص: {missing}")
    return {"symbol": symbol, **{k: setup[k] for k in ENGINE_FIELDS}, "risk_pct": risk_pct, "plan_class": plan_class,
            "journal_row_ready": bool(journal_ready), "news_blackout": bool(news_blackout)}


def build_state(st: dict, equity: float, open_positions: list) -> dict:
    return {**{k: st[k] for k in ("initial_equity", "day_start_equity", "week_start_equity", "peak_equity")},
            "equity": equity, "open_positions": open_positions}
