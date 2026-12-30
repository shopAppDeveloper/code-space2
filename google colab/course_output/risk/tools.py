"""لایه‌ی ابزار (function calling) روی risk_calc برای هر LLM/ایجنت: ورودی/خروجی JSON ساده.
استفاده: tools.handle("calc_position", {...}) → dict. فهرست اسکیما: tools.TOOLS (قالب JSON Schema، سازگار با Claude/OpenAI tools).
هیچ سفارشی ثبت نمی‌شود. خطاها به‌صورت {"error": "..."} برمی‌گردند تا مدل حدس نزند."""
from __future__ import annotations
import datetime as dt
import risk_calc as R

_CFG = None
def cfg():
    global _CFG
    if _CFG is None: _CFG = R.load_config()
    return _CFG


def calc_position(a: dict) -> dict:
    spec = R.spec_for(cfg(), a["symbol"])
    r = R.position_size(a["balance"], a["risk_pct"], a["entry"], a["stop"], spec, cap_pct=cfg()["risk"]["absolute_cap_pct"])
    r["symbol"] = a["symbol"]
    if not spec.verified: r["warning"] = "مشخصات نماد از بروکر تأیید نشده؛ لات را قبل از استفاده با Symbol Specification بروکر چک کن"
    return r


def score_plan(a: dict) -> dict:
    s = R.plan_score(a["flags"], cfg()); c = R.plan_class(s, cfg())
    return {"score": s, "max": cfg()["plan"]["max_total_score"], "class": c, "risk_pct": R.class_risk_pct(c, cfg())}


def check_trade(a: dict) -> dict:
    return R.pre_trade_check(a["trade"], a["state"], cfg())   # تاریخ فقط از ساعت سیستم؛ مدل نمی‌تواند تعیین کند


FUNCS = {"calc_position": calc_position, "score_plan": score_plan, "check_trade": check_trade}

def handle(name: str, args: dict) -> dict:
    try:
        return FUNCS[name](args)
    except KeyError as e:
        return {"error": f"ورودی/ابزار ناشناخته یا ناقص: {e}"}
    except (ValueError, TypeError) as e:
        return {"error": str(e)}

_NUM = {"type": "number"}
TOOLS = [
    {"name": "calc_position", "description": "اندازه‌ی لات از بالانس، درصد ریسک، قیمت ورود و استاپ. لات را هرگز از حافظه نگو؛ فقط از این ابزار. فاصله‌ی استاپ به قیمت (نه پیپ).",
     "input_schema": {"type": "object", "required": ["symbol", "balance", "risk_pct", "entry", "stop"],
                      "properties": {"symbol": {"type": "string", "enum": ["XAUUSD", "BTCUSD"]}, "balance": _NUM, "risk_pct": _NUM, "entry": _NUM, "stop": _NUM}}},
    {"name": "score_plan", "description": "امتیاز پلن مکتوب (حداکثر ۱۱۰) و کلاس ریسک. flags چهار بلوک analysis/trend/state/strategy با کلیدهای true/false.",
     "input_schema": {"type": "object", "required": ["flags"], "properties": {"flags": {"type": "object"}}}},
    {"name": "check_trade", "description": "نگهبان سخت پیش از هر ورود. state باید initial_equity هم داشته باشد (اجباری). اگر allowed=false سفارش/سیگنال ورود نده و violations را بگو.",
     "input_schema": {"type": "object", "required": ["trade", "state"],
                      "properties": {"trade": {"type": "object", "description": "symbol, direction(buy|sell), entry, stop, tp1, risk_pct, counter_trend, journal_row_ready, news_blackout (همه اجباری؛ بولی)، plan_class اجباری (high_risk|normal|ideal؛ از score_plan)"},
                                     "state": {"type": "object", "description": "equity, day_start_equity, week_start_equity, peak_equity, open_positions[{risk_pct}]"}}}},
]
