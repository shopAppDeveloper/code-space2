import json, tempfile, unittest
from pathlib import Path
from runner.context import build_state, build_trade, write_pending

SETUP = dict(direction="buy", entry=2000.0, stop=1997.0, tp1=2004.0, counter_trend=True)

class Ctx(unittest.TestCase):
    def test_pending_written_and_verified(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "j.jsonl"; self.assertTrue(write_pending(p, {"candle": "x"}))
            self.assertEqual(json.loads(p.read_text().splitlines()[-1])["status"], "pending")
    def test_pending_fails_closed(self):
        self.assertFalse(write_pending(Path("/proc/nope/j.jsonl"), {"a": 1}))
        self.assertFalse(write_pending(Path("/tmp"), {"a": 1}))              # مسیر پوشه
        self.assertFalse(write_pending(Path("/tmp/x_j.jsonl"), {"a": object()}))   # غیرسریالایزشدنی
    def test_model_cannot_override_flags(self):
        t = build_trade("XAUUSD", {**SETUP, "counter_trend_model": False, "journal_row_ready": True, "news_blackout": False},
                        0.5, "high_risk", False, True)
        self.assertTrue(t["counter_trend"]); self.assertFalse(t["journal_row_ready"]); self.assertTrue(t["news_blackout"])
        self.assertNotIn("counter_trend_model", t)
    def test_incomplete_setup_raises(self):
        with self.assertRaises(ValueError): build_trade("XAUUSD", {"direction": "buy"}, 0.5, "high_risk", True, False)
    def test_state(self):
        s = build_state(dict(initial_equity=1, day_start_equity=1, week_start_equity=1, peak_equity=1, junk=9), 1.0, [])
        self.assertNotIn("junk", s); self.assertEqual(s["equity"], 1.0)

if __name__ == "__main__": unittest.main()
