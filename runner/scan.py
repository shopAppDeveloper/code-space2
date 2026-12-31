"""ستاپ‌های کل تاریخچه برای بازبینی چشمی (نه بک‌تست؛ نتیجه‌ی معامله حساب نمی‌شود).
python -m runner.scan --broker mt5   |   python -m runner.scan --broker replay --csv gold.csv"""
import argparse, csv
from runner.runner import E, find_setup

def scan(bars, pip=0.1, window=400):
    cs = [E.Candle(*v) for _, v in bars]
    for i in range(60, len(cs) + 1):
        s = find_setup(cs[max(0, i - window):i], pip)
        if s: yield {"candle_utc": bars[i - 1][0].isoformat(), **{k: s[k] for k in ("direction", "entry", "stop", "tp1", "trend", "counter_trend")}}

def main():
    a = argparse.ArgumentParser()
    a.add_argument("--broker", choices=["mt5", "replay"], required=True)
    a.add_argument("--csv"); a.add_argument("--symbol", default="XAUUSD"); a.add_argument("--tf", default="M15")
    a.add_argument("--bars", type=int, default=5000); a.add_argument("--out", default="setups.csv")
    x = a.parse_args()
    if x.broker == "mt5":
        from broker.mt5 import MT5Broker
        bars = MT5Broker().candles(x.symbol, x.tf, x.bars)[:-1]
    else:
        from broker.replay import ReplayBroker
        bars = ReplayBroker(x.csv).candles(x.symbol, x.tf, x.bars)
    rows = list(scan(bars))
    with open(x.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["candle_utc", "direction", "entry", "stop", "tp1", "trend", "counter_trend"]); w.writeheader(); w.writerows(rows)
    print(f"{len(bars)} کندل، {len(rows)} ستاپ → {x.out}")

if __name__ == "__main__": main()
