"""ابزار ژورنال دمو: افزودن ردیف معتبر به trades.csv و ساخت خلاصه‌ی هفتگی (طبق JOURNAL_SPEC.md).
فقط می‌خواند/می‌نویسد؛ داده‌ی ساختگی نمی‌سازد. شناسه‌ی علت: S1..S5 موفقیت، F1..F5 شکست، unknown."""
from __future__ import annotations
import csv, collections, datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV = HERE / "trades.csv"
COLUMNS = next(csv.reader(CSV.open(encoding="utf-8"))) if CSV.exists() else []
DECISIONS = {"enter", "wait", "no_trade"}
CAUSES = {f"S{i}" for i in range(1, 6)} | {f"F{i}" for i in range(1, 6)} | {"unknown", ""}


def add_row(row: dict, path: Path = CSV) -> None:
    """ردیف را اعتبارسنجی و اضافه می‌کند. ستون ناشناخته/کد علت نامعتبر → خطا."""
    cols = next(csv.reader(path.open(encoding="utf-8")))
    extra = set(row) - set(cols)
    if extra: raise ValueError(f"ستون ناشناخته: {sorted(extra)}")
    if row.get("decision") not in DECISIONS: raise ValueError("decision باید enter/wait/no_trade باشد")
    if row.get("outcome_cause_code", "") not in CAUSES: raise ValueError("کد علت نامعتبر")
    if row.get("decision") == "enter":
        for k in ("symbol", "direction", "setup_ids", "entry", "sl", "tp1", "lot", "risk_pct"):
            if not str(row.get(k, "")).strip(): raise ValueError(f"قبل از ورود پر شود: {k}")
    with path.open("a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=cols).writerow({c: row.get(c, "") for c in cols})


def _f(x):
    try: return float(x)
    except (TypeError, ValueError): return None


def weekly_summary(path: Path = CSV) -> str:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    closed = [r for r in rows if r.get("decision") == "enter" and _f(r.get("result_r")) is not None]
    if not closed:
        return "هنوز معامله‌ی بسته‌شده‌ای ثبت نشده؛ آماری برای گزارش نیست."
    wins = [r for r in closed if _f(r["result_r"]) > 0]; n = len(closed)
    avg_win = sum(_f(r["result_r"]) for r in wins) / len(wins) if wins else 0.0
    losses = [r for r in closed if _f(r["result_r"]) <= 0]
    avg_loss = sum(_f(r["result_r"]) for r in losses) / len(losses) if losses else 0.0
    out = [f"# خلاصه‌ی ژورنال — {dt.date.today()}", "",
           f"- معاملات بسته‌شده: {n} | وین‌ریت: {len(wins)/n:.0%} | میانگین R: {sum(_f(r['result_r']) for r in closed)/n:+.2f}",
           f"- میانگین سود: {avg_win:+.2f}R | میانگین ضرر: {avg_loss:+.2f}R",
           f"- نمونه کم است (<۳۰)؛ نتیجه‌گیری قاعده‌ای ممنوع (JOURNAL_SPEC بند ۵)." if n < 30 else "- حجم نمونه برای بازبینی قاعده کافی است (≥۳۰) و فقط با تأیید کاربر."]
    cc = collections.Counter(r.get("outcome_cause_code") or "unknown" for r in closed)
    out += ["", "## علت‌های پرتکرار", *[f"- {k}: {v}" for k, v in cc.most_common(3)]]
    by = collections.defaultdict(list)
    for r in closed:
        for sid in filter(None, (r.get("setup_ids") or "").split(";")): by[sid.strip()].append(_f(r["result_r"]))
    out += ["", "## بر اساس قاعده/ستاپ", "| ستاپ | تعداد | وین‌ریت | میانگین R |", "|---|---|---|---|"]
    for sid, xs in sorted(by.items()):
        out.append(f"| {sid} | {len(xs)} | {sum(x > 0 for x in xs)/len(xs):.0%} | {sum(xs)/len(xs):+.2f} |")
    viol = [r for r in closed if (r.get("violations") or "").strip()]
    out += ["", f"- معاملات با نقض قاعده: {len(viol)} از {n}"]
    return "\n".join(out)


if __name__ == "__main__":
    print(weekly_summary())
