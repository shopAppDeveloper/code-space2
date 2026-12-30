import datetime as dt, unittest, copy
import risk_calc as R

CFG = R.load_config()
XAU = R.spec_for(CFG, "XAUUSD")
TODAY = dt.date(2026, 12, 30)

def trade(**k):
    t = dict(symbol="XAUUSD", direction="buy", entry=1900.0, stop=1898.0, tp1=1904.0, risk_pct=1.0,
             counter_trend=False, journal_row_ready=True, news_blackout=False)
    t.update(k); return t

def state(**k):
    s = dict(equity=2000, day_start_equity=2000, week_start_equity=2000, peak_equity=2000, open_positions=[])
    s.update(k); return s

class Size(unittest.TestCase):
    def test_golden_1(self):   # ۲۰۰۰$، ۱٪، ۲۰ پیپ × ۱۰$ = ۰٫۱ لات
        self.assertEqual(R.position_size(2000, 1.0, 1900, 1898, XAU)["lot"], 0.1)
    def test_golden_2(self):   # ۲۵۰۰$، ۰٫۵٪، ۳۰ پیپ → ≈۰٫۰۴۲ → ۰٫۰۴ (نه ۰٫۰۸ جزوه)
        r = R.position_size(2500, 0.5, 1900, 1897, XAU)
        self.assertEqual(r["lot"], 0.04); self.assertLessEqual(r["risk_usd_actual"], r["risk_usd_target"])
    def test_never_rounds_up(self):
        r = R.position_size(2500, 0.5, 1900, 1897, XAU); self.assertLess(r["lot"], r["lot_raw"])
    def test_below_min_rejected(self):
        r = R.position_size(500, 0.5, 1900, 1890, XAU); self.assertFalse(r["ok"]); self.assertEqual(r["lot"], 0.0)
    def test_zero_stop(self):
        self.assertFalse(R.position_size(2000, 1, 1900, 1900, XAU)["ok"])
    def test_sell_same_as_buy(self):
        self.assertEqual(R.position_size(2000, 1, 1900, 1902, XAU)["lot"], R.position_size(2000, 1, 1900, 1898, XAU)["lot"])
    def test_btc_needs_spec(self):
        with self.assertRaises(ValueError): R.spec_for(CFG, "BTCUSD")
    def test_btc_with_broker_spec(self):
        sp = R.spec_for(CFG, "BTCUSD", broker=dict(contract_size=1, lot_step=0.01, lot_min=0.01, lot_max=10))
        r = R.position_size(2000, 1.0, 30000, 29800, sp)   # ریسک ۲۰$ ÷ (۱×۲۰۰) = ۰٫۱
        self.assertEqual(r["lot"], 0.1); self.assertTrue(r["spec_verified"])
    def test_pip_value(self):
        self.assertEqual(XAU.pip_value_per_lot(), 10.0)

class Plan(unittest.TestCase):
    def test_full_score(self):
        f = {b: {k: True for k in v} for b, v in CFG["plan"]["score_weights"].items()}
        self.assertEqual(R.plan_score(f, CFG), 110)
    def test_classes(self):
        self.assertEqual(R.plan_class(80, CFG), "ideal"); self.assertEqual(R.plan_class(79.9, CFG), "normal")
        self.assertEqual(R.plan_class(70, CFG), "normal"); self.assertEqual(R.plan_class(69, CFG), "high_risk")
    def test_rulebook_risk_not_workbook(self):
        self.assertEqual([R.class_risk_pct(c, CFG) for c in ("high_risk", "normal", "ideal")], [0.5, 1.0, 1.5])

class Guard(unittest.TestCase):
    def chk(self, t=None, s=None, cfg=CFG): return R.pre_trade_check(t or trade(), s or state(), cfg, TODAY)
    def test_ok(self):
        r = self.chk(); self.assertTrue(r["allowed"], r)
    def test_no_stop(self):
        self.assertFalse(self.chk(trade(stop=None))["allowed"])
    def test_wrong_side_stop(self):
        self.assertFalse(self.chk(trade(stop=1902.0))["allowed"])
    def test_rr_below_one(self):
        self.assertFalse(self.chk(trade(tp1=1901.0))["allowed"])
    def test_no_tp1(self):
        self.assertFalse(self.chk(trade(tp1=None))["allowed"])
    def test_risk_over_cap(self):
        self.assertFalse(self.chk(trade(risk_pct=2.5))["allowed"])
    def test_max_open(self):
        self.assertFalse(self.chk(s=state(open_positions=[{"risk_pct": 1}] * 4))["allowed"])
    def test_counter_trend_first_year(self):
        self.assertFalse(self.chk(trade(counter_trend=True))["allowed"])
    def test_counter_trend_after_year(self):
        c = copy.deepcopy(CFG); c["experience"].update(status="started", trading_start_date="2025-01-01")
        self.assertTrue(R.pre_trade_check(trade(counter_trend=True), state(), c, TODAY)["allowed"])
    def test_journal_required(self):
        self.assertFalse(self.chk(trade(journal_row_ready=False))["allowed"])
    def test_news(self):
        self.assertFalse(self.chk(trade(news_blackout=True))["allowed"])
    def test_daily_warn_at_4(self):
        r = self.chk(s=state(equity=1920)); self.assertTrue(r["allowed"]); self.assertTrue(any("هشدار" in x for x in r["warnings"]))
    def test_daily_block_at_5(self):
        self.assertFalse(self.chk(s=state(equity=1900))["allowed"])
    def test_weekly_block(self):
        self.assertFalse(self.chk(s=state(equity=1800, day_start_equity=1800))["allowed"])
    def test_drawdown_block(self):
        self.assertFalse(self.chk(s=state(equity=1700, day_start_equity=1700, week_start_equity=1700, peak_equity=2000))["allowed"])
    def test_lifetime_block_at_20(self):
        r = self.chk(s=state(equity=1600, day_start_equity=1600, week_start_equity=1600, peak_equity=1600, initial_equity=2000))
        self.assertTrue(any("کل دوران" in x for x in r["violations"]))
    def test_lifetime_ok_and_missing_initial_warns(self):
        r = self.chk(s=state(initial_equity=2000)); self.assertFalse(any("کل دوران" in x for x in r["violations"]))
        self.assertTrue(any("initial_equity" in x for x in self.chk()["warnings"]))
    def test_total_risk_warning(self):
        r = self.chk(s=state(open_positions=[{"risk_pct": 1.0}])); self.assertTrue(any("2.00" in x for x in r["warnings"]))
    def test_mode_is_signal_only(self):
        self.assertEqual(self.chk()["mode"], "demo_signal")

if __name__ == "__main__":
    unittest.main()
