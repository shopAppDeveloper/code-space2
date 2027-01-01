"""فقط سیگنال. هیچ سفارشی ثبت نمی‌شود.
python -m runner.runner --broker replay --csv data.csv --once"""
import argparse, datetime as dt, json, math, os, sys, time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "engine"), str(ROOT / "google colab/course_output/risk")]
import definitions as E
import risk_calc as R
from broker.base import TF_MINUTES
from runner.model import opencode_veto

UTC, STOP_PIPS, PLAN_CLASS = dt.timezone.utc, 3, "high_risk"   # محافظه‌کارانه: همیشه ۰٫۵٪

def find_setup(cs, pip):
    """شکست سه‌شرطی کندل آخر از سطح آخرین گره‌ی مینور. None = ستاپ نیست."""
    if len(cs) < 60: return None
    before = cs[:-1]
    minor, major = E.pivots(before, E.MINOR), E.pivots(before, E.MAJOR)
    last = {(k, name): next((p for p in reversed(pv) if p.kind == k), None)
            for name, pv in (("mi", minor), ("ma", major)) for k in "HL"}
    if None in last.values(): return None
    atr = E.mean_body(before, minor[-1].index, len(before))
    for side, kind, other in (("buy", "H", "L"), ("sell", "L", "H")):
        level = E.zone(before, last[kind, "mi"])
        fresh = before[-1].c <= level[1] if side == "buy" else before[-1].c >= level[0]
        if not fresh or not E.is_breakout(cs[-1], level, "up" if side == "buy" else "down", atr): continue
        depth = last["H", "ma"].price - last["L", "ma"].price
        sign = 1 if side == "buy" else -1
        entry, stop = cs[-1].c, last[other, "mi"].price - sign * STOP_PIPS * pip
        if depth <= 0 or (entry - stop) * sign <= 0: return None
        tr = E.trend(major)
        with_trend = tr.startswith("up" if side == "buy" else "down")
        return {"direction": side, "entry": round(entry, 3), "stop": round(stop, 3), "tp1": round(entry + sign * depth, 3),
                "trend": tr, "counter_trend": not with_trend, "level": level, "atr_body": round(atr, 3)}
    return None

def news_blackout(path, now, minutes):
    """نبود یا کهنه بودن تقویم = خاموشی."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        parse = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if parse(d["covered_until"]) < now: return True
        return any(abs((parse(e) - now).total_seconds()) <= minutes * 60 for e in d["events"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return True

def update_state(path, acc, now, tz):
    path = Path(path)
    s = json.loads(path.read_text()) if path.exists() else {}
    local = now.astimezone(ZoneInfo(tz))
    day, week = local.date().isoformat(), "%d-%02d" % local.isocalendar()[:2]
    start = max(s.get("last_equity", acc.balance), acc.equity)     # هرگز کمتر از واقع فرض نشود
    if s.get("day") != day: s.update(day=day, day_start_equity=start)
    if s.get("week") != week: s.update(week=week, week_start_equity=start)
    s.setdefault("initial_equity", max(acc.balance, acc.equity))
    s["peak_equity"] = max(s.get("peak_equity", acc.equity), acc.equity)
    s["last_equity"] = acc.equity
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(s))
    return s

def open_risk(acc, equity):
    out = []
    for p in acc.positions:
        if p.stop is None or p.symbol not in ("XAUUSD", "BTCUSD"): out.append({"risk_pct": 100.0}); continue
        loss = (p.entry - p.stop) if p.side == "buy" else (p.stop - p.entry)
        out.append({"risk_pct": max(0.0, loss) * p.units / equity * 100})
    return out

def step(broker, cfg, symbol, tf, home, veto, now=None):
    now = now or dt.datetime.now(UTC)
    home = Path(home).expanduser()
    bars = [(t, v) for t, v in broker.candles(symbol, tf, 400) if t + dt.timedelta(minutes=TF_MINUTES[tf]) <= now]
    if not bars: return {"status": "no_data"}
    age = (now - bars[-1][0]).total_seconds() / 60
    if age > 2 * TF_MINUTES[tf] + 1: return {"status": "stale_data", "age_min": round(age)}
    acc = broker.account()
    if acc.currency != "USD" or not all(math.isfinite(x) and x > 0 for x in (acc.balance, acc.equity)):
        return {"status": "bad_account"}
    st = update_state(home / "state.json", acc, now, cfg["time"].get("user_timezone", "Asia/Tehran"))
    spec = R.spec_for(cfg, symbol, broker.spec(symbol))
    setup = find_setup([E.Candle(*v) for _, v in bars], spec.pip_size or 0.1)
    if not setup: return {"status": "no_setup"}
    seen = home / f"seen_{symbol}_{tf}"
    stamp = bars[-1][0].isoformat()
    if seen.exists() and seen.read_text() == stamp: return {"status": "duplicate"}
    risk = cfg["risk"]["position_risk_pct"][PLAN_CLASS]
    size = R.position_size(acc.balance, risk, setup["entry"], setup["stop"], spec, cap_pct=cfg["risk"]["absolute_cap_pct"])
    minutes = next(x for x in cfg["symbols"] if x["name"] == symbol)["news_blackout_min"]
    journal = home / "journal.jsonl"
    with journal.open("a", encoding="utf-8") as f:
        trade = {"symbol": symbol, **{k: setup[k] for k in ("direction", "entry", "stop", "tp1", "counter_trend")},
                 "risk_pct": risk, "plan_class": PLAN_CLASS, "journal_row_ready": f.writable(),
                 "news_blackout": news_blackout(home / "news.json", now, minutes)}
        state = {**{k: st[k] for k in ("initial_equity", "day_start_equity", "week_start_equity", "peak_equity")},
                 "equity": acc.equity, "open_positions": open_risk(acc, acc.equity)}
        guard = R.pre_trade_check(trade, state, cfg, now.astimezone(ZoneInfo("Asia/Tehran")).date())
        row = {"time": now.isoformat(), "candle": stamp, "setup": setup, "lot": size.get("lot"),
               "spec_verified": spec.verified, "violations": guard["violations"], "warnings": guard["warnings"]}
        if not size["ok"]: row.update(status="blocked", violations=guard["violations"] + [size["reason"]])
        elif not guard["allowed"]: row["status"] = "blocked"
        else:
            decision, reason = veto({**trade, "trend": setup["trend"], "level": setup["level"], "timeframe": tf})
            row.update(status="signal" if decision == "approve" else "vetoed", model_reason=reason)
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    seen.write_text(stamp)
    return row

def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--broker", choices=["mt5", "ctrader", "replay", "feed"], required=True)
    a.add_argument("--csv"); a.add_argument("--account"); a.add_argument("--symbol", default="XAUUSD")
    a.add_argument("--tf", default="M15", choices=list(TF_MINUTES)); a.add_argument("--home", default="~/.fenefx")
    a.add_argument("--model"); a.add_argument("--once", action="store_true")
    a.add_argument("--source", default="twelvedata", choices=["twelvedata", "yahoo"])
    x = a.parse_args(argv)
    cfg = R.load_config()
    if cfg["run"]["mode"] != "demo_signal": sys.exit("فقط حالت demo_signal پشتیبانی می‌شود")
    veto = lambda s: opencode_veto(s, str(Path(x.home) / "agent"), x.model)
    while True:
        try:
            if x.broker == "mt5":
                from broker.mt5 import MT5Broker
                broker, now = MT5Broker(), None
            elif x.broker == "feed":
                from broker.feed import FeedBroker
                broker, now = FeedBroker(x.source, x.home), None
            elif x.broker == "ctrader":
                from broker.ctrader import CTraderBroker
                broker, now = CTraderBroker(), None
            else:
                from broker.replay import ReplayBroker
                broker = ReplayBroker(x.csv, x.account)
                now = broker.candles(x.symbol, x.tf, 1)[0][0] + dt.timedelta(minutes=TF_MINUTES[x.tf])
            print(json.dumps(step(broker, cfg, x.symbol, x.tf, x.home, veto, now), ensure_ascii=False), flush=True)
        except Exception as e:                      # خطا = بدون سیگنال
            print(json.dumps({"status": "error", "type": type(e).__name__, "detail": str(e)[:200]}, ensure_ascii=False), flush=True)
        if x.once or x.broker == "replay": return
        sec = TF_MINUTES[x.tf] * 60
        time.sleep(sec - time.time() % sec + 5)

if __name__ == "__main__": main()
