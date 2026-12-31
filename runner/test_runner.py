import datetime as dt, json, math, tempfile, unittest
from pathlib import Path
from runner import runner as N, model as M
from broker.base import Account, Position
from broker.ctrader import CTraderBroker

NOW = dt.datetime(2027, 1, 5, 12, 0, tzinfo=dt.timezone.utc)
CFG = N.R.load_config()

def breakout_series():
    for a in (.3, .2, .15, .1, .05):
        close = [2000 + a * i + 8 * math.sin(i / 6) for i in range(400)]
        cs = [(x, max(x, y) + .2, min(x, y) - .2, y) for x, y in zip(close, close[1:])]
        for n in range(100, 399):
            o = cs[n - 1][3]
            for jump in (1.2, 2, 3, 4, 6, 10, 16):
                seq = cs[:n] + [(o, o + jump + .1, o - .1, o + jump)]
                s = N.find_setup([N.E.Candle(*v) for v in seq], .1)
                if s and s["direction"] == "buy" and not s["counter_trend"] and s["tp1"] - s["entry"] >= s["entry"] - s["stop"]:
                    return seq
    raise AssertionError("ستاپ آزمایشی ساخته نشد")

SERIES = breakout_series()

class Fake:
    def __init__(self, equity=10000, positions=(), lag=0):
        self.acc, self.lag = Account(10000, equity, "USD", tuple(positions)), lag
    def candles(self, s, tf, n):
        k = len(SERIES)
        return [(NOW - dt.timedelta(minutes=15 * (k - i + self.lag)), v) for i, v in enumerate(SERIES)][-n:]
    def account(self): return self.acc
    def spec(self, s): return {"contract_size": 100, "lot_step": .01, "lot_min": .01, "lot_max": 50, "pip_size": .1}

class T(unittest.TestCase):
    def go(self, broker=None, news=True, veto=("approve", "ok")):
        d = tempfile.mkdtemp()
        if news:
            (Path(d) / "news.json").write_text(json.dumps({"covered_until": "2027-01-06T00:00:00Z", "events": []}))
        self.calls = []
        v = lambda s: (self.calls.append(s), veto)[1]
        return N.step(broker or Fake(), CFG, "XAUUSD", "M15", d, v, NOW), d

    def test_signal(self):
        r, d = self.go()
        self.assertEqual(r["status"], "signal", r)
        self.assertTrue(r["spec_verified"]); self.assertGreater(r["lot"], 0)
        again = N.step(Fake(), CFG, "XAUUSD", "M15", d, lambda s: ("approve", ""), NOW)
        self.assertEqual(again["status"], "duplicate")

    def test_blocked_never_calls_model(self):
        for kw in (dict(news=False), dict(broker=Fake(equity=9000)),
                   dict(broker=Fake(positions=[Position("XAUUSD", "buy", 1, 2000, None)]))):
            r, _ = self.go(**kw)
            self.assertEqual(r["status"], "blocked", r); self.assertEqual(self.calls, [])

    def test_veto_and_stale(self):
        self.assertEqual(self.go(veto=("reject", "x"))[0]["status"], "vetoed")
        self.assertEqual(self.go(broker=Fake(lag=10))[0]["status"], "stale_data")

    def test_parse_fail_closed(self):
        for bad in ("", "approve", '{"decision":"yes"}', None):
            self.assertEqual(M.parse(bad)[0], "reject")
        self.assertEqual(M.parse('x {"decision":"approve","reason":"a"}')[0], "approve")

    def test_workdir_outside_repo(self):
        with self.assertRaises(ValueError): M.prepare(N.ROOT / "x")
        w = M.prepare(tempfile.mkdtemp())
        self.assertFalse(list(w.rglob("*GOLDEN*")))

    def test_ctrader_is_read_only(self):
        sent = []
        class WS:
            def send(s, m): sent.append(json.loads(m))
            def recv(s, timeout=None):
                m = sent[-1]
                return json.dumps({"clientMsgId": m["clientMsgId"], "payloadType": m["payloadType"] + 1,
                                   "payload": {"symbol": [{"symbolName": "XAUUSD", "symbolId": "41"}]}})
        b = CTraderBroker(ws=WS(), env={k: "1" for k in ("CTRADER_CLIENT_ID", "CTRADER_CLIENT_SECRET", "CTRADER_ACCESS_TOKEN", "CTRADER_ACCOUNT_ID")})
        for order_type in (2106, 2108, 2109, 2110, 2111):
            with self.assertRaises(PermissionError): b._call(order_type, {})
        self.assertFalse({m["payloadType"] for m in sent} & {2106, 2108, 2109, 2110, 2111})

    def test_replay_csv_formats(self):
        from broker.replay import ReplayBroker
        p = Path(tempfile.mkdtemp()) / "a.csv"
        for text in ("timestamp,open,high,low,close\n1800000000000,1,2,0.5,1.5\n",
                     "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\n2027.01.15\t08:00:00\t1\t2\t0.5\t1.5\n"):
            p.write_text(text)
            t, v = ReplayBroker(p).candles("XAUUSD", "M15", 1)[0]
            self.assertEqual((t.year, v), (2027, (1.0, 2.0, 0.5, 1.5)))

    def test_mt5_read_only_demo_only(self):
        import time
        from types import SimpleNamespace as NS
        from broker.mt5 import MT5Broker
        class Fake5:
            ACCOUNT_TRADE_MODE_DEMO, TIMEFRAME_M15, mode, positions = 0, 15, 0, ()
            def initialize(s): return True
            def account_info(s): return NS(trade_mode=s.mode, balance=100.0, equity=100.0, currency="USD")
            def symbol_select(s, *a): return True
            def symbol_info_tick(s, n): return NS(time=time.time() + 7200)
            def copy_rates_from_pos(s, *a): return [dict(time=1800007200, open=1, high=2, low=0, close=1)]
            def positions_get(s): return s.positions
            def orders_get(s): return ()
            def last_error(s): return 0
            def order_send(s, *a): raise AssertionError("سفارش ممنوع")
        f = Fake5(); b = MT5Broker(f, env={})
        self.assertEqual(b.candles("XAUUSD", "M15", 1)[0][0].timestamp(), 1800000000)
        self.assertEqual(b.account().positions, ())
        f.positions = None
        with self.assertRaises(RuntimeError): b.account()
        f.mode = 2
        with self.assertRaises(PermissionError): MT5Broker(f, env={})

    def test_scan_runs(self):
        from runner.scan import scan
        self.assertTrue(list(scan(Fake().candles("XAUUSD", "M15", 999))))

if __name__ == "__main__": unittest.main()
