"""تعریف‌های عددی پیشنهادی (v0). شرح و منبع: docs/NUMERIC_DEFINITIONS.md
فقط کندل‌های بسته‌شده را بدهید. هیچ سفارشی ثبت نمی‌شود."""
from dataclasses import dataclass

MAJOR, MINOR = (12, 26), (6, 13)

@dataclass(frozen=True)
class Candle:
    o: float; h: float; l: float; c: float
    @property
    def body(self): return abs(self.c - self.o)

@dataclass(frozen=True)
class Pivot:
    index: int; price: float; kind: str; confirmed_at: int  # kind: 'H' | 'L'

def ema(values, n):
    k, out = 2 / (n + 1), []
    for v in values:
        out.append(v if not out else out[-1] + k * (v - out[-1]))
    return out

def pivots(cs, params=MAJOR):
    """سوئینگ = بیشینه/کمینه‌ی هر فاز MACD؛ فقط پس از تغییر فاز تأیید می‌شود."""
    close = [x.c for x in cs]
    macd = [a - b for a, b in zip(ema(close, params[0]), ema(close, params[1]))]
    out, start, sign = [], None, 0
    for i in range(params[1], len(cs)):          # دوره‌ی گرم‌شدن کنار گذاشته می‌شود
        s = (macd[i] > 0) - (macd[i] < 0) or sign
        if sign and s != sign:
            seg = range(start, i)
            if sign > 0:
                j = max(seg, key=lambda k: cs[k].h); out.append(Pivot(j, cs[j].h, 'H', i))
            else:
                j = min(seg, key=lambda k: cs[k].l); out.append(Pivot(j, cs[j].l, 'L', i))
        if s != sign:
            start, sign = i, s
    return out

def trend(pv):
    """'up_strong' | 'up_weak' | 'down_strong' | 'down_weak' | 'undefined'"""
    hs = [p.price for p in pv if p.kind == 'H'][-2:]
    ls = [p.price for p in pv if p.kind == 'L'][-2:]
    if len(hs) < 2 or len(ls) < 2: return 'undefined'
    if hs[1] > hs[0] and ls[1] > ls[0]:
        return 'up_strong' if ls[1] > hs[0] else 'up_weak'
    if hs[1] < hs[0] and ls[1] < ls[0]:
        return 'down_strong' if hs[1] < ls[0] else 'down_weak'
    return 'undefined'

def zone(cs, pivot):
    c = cs[pivot.index]; return (c.l, c.h)

def mean_body(cs, start, end):
    seg = cs[start:end]
    return sum(c.body for c in seg) / len(seg) if seg else 0.0

def is_breakout(candle, level, direction, atr_body):
    """سه شرط. level=(low, high)، atr_body = میانگین بدنه‌ی گام آخر."""
    if direction not in ('up', 'down'): raise ValueError('direction')
    if atr_body <= 0 or candle.body <= 0: return False
    lo, hi = level
    bottom, top = sorted((candle.o, candle.c))
    if direction == 'up':
        right_way, beyond, past = candle.c > candle.o, top - max(bottom, hi), candle.c > hi
    else:
        right_way, beyond, past = candle.c < candle.o, min(top, lo) - bottom, candle.c < lo
    return right_way and candle.body >= 1.5 * atr_body and beyond / candle.body > 0.5 and past

def is_spike(cs, atr_body, n=5, min_same=4, min_move=3.0):
    """پیشنهادی (نه از دوره): حرکت تند و تقریباً بدون هم‌پوشانی. 'up' | 'down' | None"""
    if len(cs) < n or atr_body <= 0: return None
    seg = cs[-n:]
    move = seg[-1].c - seg[0].o
    d = 1 if move > 0 else -1
    if abs(move) < min_move * atr_body: return None
    if sum((c.c - c.o) * d > 0 for c in seg) < min_same: return None
    for a, b in zip(seg, seg[1:]):
        if (b.c - (a.o + a.c) / 2) * d < 0: return None
    return 'up' if d > 0 else 'down'
