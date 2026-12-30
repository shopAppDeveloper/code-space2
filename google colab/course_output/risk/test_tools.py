import json, unittest
import tools as T

class Tools(unittest.TestCase):
    def test_calc(self):
        r = T.handle("calc_position", dict(symbol="XAUUSD", balance=2000, risk_pct=1, entry=1900, stop=1898))
        self.assertEqual(r["lot"], 0.1); self.assertIn("warning", r)
    def test_calc_btc_without_spec_is_error(self):
        self.assertIn("error", T.handle("calc_position", dict(symbol="BTCUSD", balance=2000, risk_pct=1, entry=30000, stop=29800)))
    def test_missing_arg(self):
        self.assertIn("error", T.handle("calc_position", dict(symbol="XAUUSD")))
    def test_unknown_tool(self):
        self.assertIn("error", T.handle("nope", {}))
    def test_score(self):
        r = T.handle("score_plan", dict(flags={"strategy": {"miner_eoc": True, "acd_setup": True}, "analysis": {"M30": True, "H1": True, "H4": True, "D": True},
                                              "trend": {"m1": True, "m5": True, "m15": True}, "state": {"macd": True, "minor_line": True, "major_line": True, "slope": True}}))
        self.assertEqual(r["score"], 85.0); self.assertEqual(r["class"], "ideal"); self.assertEqual(r["risk_pct"], 1.5)
    def test_check(self):
        tr = dict(symbol="XAUUSD", direction="buy", entry=1900, stop=1898, tp1=1904, risk_pct=1, plan_class="normal", counter_trend=False, journal_row_ready=True, news_blackout=False)
        st = dict(equity=2000, initial_equity=2000, day_start_equity=2000, week_start_equity=2000, peak_equity=2000, open_positions=[])
        self.assertTrue(T.handle("check_trade", dict(trade=tr, state=st, today="2026-12-30"))["allowed"])
    def test_calc_cap(self):
        self.assertFalse(T.handle("calc_position", dict(symbol="XAUUSD", balance=1000, risk_pct=50, entry=2000, stop=1997))["ok"])
    def test_check_empty_denied(self):
        r = T.handle("check_trade", dict(trade={}, state={})); self.assertFalse(r["allowed"])
    def test_R1_model_cannot_set_today(self):
        tr = dict(symbol="XAUUSD", direction="buy", entry=2000, stop=1997, tp1=2004, risk_pct=0.5, plan_class="high_risk",
                  counter_trend=True, journal_row_ready=True, news_blackout=False)
        st = dict(equity=1000, initial_equity=1000, day_start_equity=1000, week_start_equity=1000, peak_equity=1000, open_positions=[])
        self.assertFalse(T.handle("check_trade", dict(trade=tr, state=st, today="2029-01-01"))["allowed"])   # سال اول هنوز برقرار
        self.assertNotIn("today", json.dumps(T.TOOLS))
    def test_R4_model_cannot_set_spec(self):
        base = dict(symbol="XAUUSD", balance=1000, risk_pct=1, entry=2000, stop=1997)
        r = T.handle("calc_position", {**base, "broker": {"contract_size": 1}})
        self.assertEqual(r["lot"], T.handle("calc_position", base)["lot"]); self.assertFalse(r["spec_verified"])
        self.assertNotIn("broker", json.dumps(T.TOOLS))
    def test_schema_is_json(self):
        json.dumps(T.TOOLS); self.assertEqual({t["name"] for t in T.TOOLS}, set(T.FUNCS))

if __name__ == "__main__":
    unittest.main()
