import datetime as dt, unittest
from broker.feed import FeedBroker

TD = {"values": [{"datetime": "2027-01-01 10:15:00", "open": "2000", "high": "2002", "low": "1999", "close": "2001"},
                 {"datetime": "2027-01-01 10:00:00", "open": "1999", "high": "2001", "low": "1998", "close": "2000"}]}
YF = {"chart": {"result": [{"timestamp": [1798797600, 1798798500, 1798799400],
                            "indicators": {"quote": [{"open": [1, 2, None], "high": [2, 3, None], "low": [1, 2, None], "close": [2, 3, None]}]}}]}}

class Feed(unittest.TestCase):
    def test_twelvedata_sorted_utc(self):
        b = FeedBroker("twelvedata", env={"TWELVEDATA_API_KEY": "k"}, fetch=lambda u: TD)
        c = b.candles("XAUUSD", "M15", 10)
        self.assertEqual(len(c), 2); self.assertLess(c[0][0], c[1][0]); self.assertEqual(c[0][0].tzinfo, dt.timezone.utc)
    def test_no_key_errors(self):
        with self.assertRaises(RuntimeError): FeedBroker("twelvedata", env={}, fetch=lambda u: TD).candles("XAUUSD", "M15", 5)
    def test_api_error_is_error(self):
        with self.assertRaises(RuntimeError):
            FeedBroker("twelvedata", env={"TWELVEDATA_API_KEY": "k"}, fetch=lambda u: {"status": "error", "message": "x"}).candles("XAUUSD", "M15", 5)
    def test_yahoo_drops_null_candle(self):
        self.assertEqual(len(FeedBroker("yahoo", fetch=lambda u: YF).candles("BTCUSD", "M15", 10)), 2)
    def test_yahoo_no_h4(self):
        with self.assertRaises(ValueError): FeedBroker("yahoo", fetch=lambda u: YF).candles("BTCUSD", "H4", 5)
    def test_garbage_is_error(self):
        with self.assertRaises(RuntimeError): FeedBroker("yahoo", fetch=lambda u: {}).candles("BTCUSD", "M15", 5)
    def test_unknown_symbol(self):
        with self.assertRaises(ValueError): FeedBroker("yahoo", fetch=lambda u: YF).candles("FOOBAR", "M15", 5)
    def test_paper_account(self):
        a = FeedBroker("yahoo", home="/nonexistent_x", env={"PAPER_BALANCE": "5000"}).account()
        self.assertEqual((a.balance, a.equity, a.positions), (5000.0, 5000.0, ()))

if __name__ == "__main__": unittest.main()
