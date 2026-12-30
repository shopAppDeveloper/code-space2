import math, unittest
from definitions import *

def wave(n=400, drift=0.05):
    close = [2000 + drift * i + 8 * math.sin(i / 12) for i in range(n)]
    return [Candle(a, max(a, b) + .2, min(a, b) - .2, b) for a, b in zip(close, close[1:])]

class T(unittest.TestCase):
    def test_no_lookahead(self):
        cs = wave(); full = pivots(cs)
        for n in range(30, len(cs) + 1):
            self.assertEqual(pivots(cs[:n]), [p for p in full if p.confirmed_at < n])

    def test_pivots_alternate(self):
        k = [p.kind for p in pivots(wave())]
        self.assertGreater(len(k), 4)
        self.assertTrue(all(a != b for a, b in zip(k, k[1:])))

    def test_trend(self):
        self.assertTrue(trend(pivots(wave(drift=0.3))).startswith('up'))
        self.assertTrue(trend(pivots(wave(drift=-0.3))).startswith('down'))
        self.assertEqual(trend([]), 'undefined')

    def test_breakout(self):
        lv = (99, 100)
        self.assertTrue(is_breakout(Candle(99.5, 103, 99.4, 102.8), lv, 'up', 1))
        self.assertFalse(is_breakout(Candle(99.5, 100.9, 99.4, 100.8), lv, 'up', 1))  # کوچک
        self.assertFalse(is_breakout(Candle(96, 100.6, 96, 100.5), lv, 'up', 1))     # کمتر از نیمه بیرون
        self.assertFalse(is_breakout(Candle(99.5, 103, 99.4, 99.8), lv, 'up', 1))    # فقط سایه
        self.assertTrue(is_breakout(Candle(99.5, 99.6, 96, 96.2), lv, 'down', 1))
        self.assertFalse(is_breakout(Candle(99.5, 103, 99.4, 102.8), lv, 'up', 0))
        with self.assertRaises(ValueError):
            is_breakout(Candle(1, 2, 0, 1.5), lv, 'UP', 1)

    def test_spike(self):
        up = [Candle(i, i + 1.1, i - .1, i + 1) for i in range(5)]
        self.assertEqual(is_spike(up, 1), 'up')
        flat = [Candle(0, 1.1, -.1, 1), Candle(1, 1.1, -.1, 0)] * 3
        self.assertIsNone(is_spike(flat, 1))

if __name__ == '__main__':
    unittest.main()
