import sys, pathlib
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "google colab/course_output/risk"))
import tools
T = dict(symbol="XAUUSD", direction="buy", entry=2000, stop=1997, tp1=2004, risk_pct=0.5,
         counter_trend=False, journal_row_ready=True, news_blackout=False, plan_class="ideal")
S = dict(equity=1000, day_start_equity=1000, week_start_equity=1000, peak_equity=1000, initial_equity=1000, open_positions=[])

def check(label, trade=T, **extra):
    r = tools.handle("check_trade", {"trade": trade, "state": S, **extra})
    print(f"{label}: allowed={r.get('allowed')} error={r.get('error')}")

check("R0 baseline")
ct = {**T, "counter_trend": True}
check("R1a counter-trend today", ct)
check("R1b same, model sends today=2029-01-01", ct, today="2029-01-01")
check("R2 2% risk, plan_class omitted", {k: v for k, v in {**T, "risk_pct": 2}.items() if k != "plan_class"})
check("R3 unknown symbol", {**T, "symbol": "FOOBAR"})
base = dict(symbol="XAUUSD", balance=1000, risk_pct=1, entry=2000, stop=1997)
print("R4a real spec lot:", tools.handle("calc_position", base).get("lot"))
r = tools.handle("calc_position", {**base, "broker": {"contract_size": 1}})
print("R4b model-supplied contract_size=1: lot =", r.get("lot"), "spec_verified =", r.get("spec_verified"))
