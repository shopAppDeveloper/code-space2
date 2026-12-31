"""اتصال فقط‌خواندنی به cTrader Open API (JSON روی WebSocket، پورت 5036).
شماره‌ی پیام‌ها از تعریف‌های protobuf بسته‌ی رسمی ctrader-open-api. روی سرور واقعی آزموده نشده است."""
import datetime as dt, json, os, uuid
from .base import Account, Position, TF_MINUTES

APP_AUTH, ACC_AUTH, ASSETS, SYMBOLS, SYMBOL, TRADER, RECONCILE, BARS, PNL = 2100, 2102, 2112, 2114, 2116, 2121, 2124, 2137, 2187
READ_ONLY = frozenset({APP_AUTH, ACC_AUTH, ASSETS, SYMBOLS, SYMBOL, TRADER, RECONCILE, BARS, PNL})
ERRORS = {50, 2132, 2142}
PERIOD = {"M5": 5, "M15": 7, "M30": 8, "H1": 9, "H4": 10}
ENV = ("CTRADER_CLIENT_ID", "CTRADER_CLIENT_SECRET", "CTRADER_ACCESS_TOKEN", "CTRADER_ACCOUNT_ID")

class CTraderBroker:
    URL = "wss://demo.ctraderapi.com:5036"      # فقط دمو

    def __init__(self, ws=None, env=os.environ):
        missing = [k for k in ENV if not env.get(k)]
        if missing: raise RuntimeError(f"متغیرهای محیطی نیست: {missing}")
        if ws is None:
            from websockets.sync.client import connect
            ws = connect(self.URL, open_timeout=15, max_size=2**22)
        self.ws, self.acc = ws, int(env["CTRADER_ACCOUNT_ID"])
        self._call(APP_AUTH, {"clientId": env["CTRADER_CLIENT_ID"], "clientSecret": env["CTRADER_CLIENT_SECRET"]}, account=False)
        self._call(ACC_AUTH, {"accessToken": env["CTRADER_ACCESS_TOKEN"]})
        self._symbols = {s["symbolName"]: int(s["symbolId"]) for s in self._call(SYMBOLS, {})["symbol"]}
        self._cache = {}

    def _call(self, kind, payload, account=True):
        if kind not in READ_ONLY: raise PermissionError(f"پیام {kind} مجاز نیست (فقط خواندن)")
        if account: payload = {"ctidTraderAccountId": self.acc, **payload}
        mid = uuid.uuid4().hex
        self.ws.send(json.dumps({"clientMsgId": mid, "payloadType": kind, "payload": payload}))
        for _ in range(50):
            m = json.loads(self.ws.recv(timeout=15))
            if m.get("payloadType") in ERRORS:
                raise RuntimeError(f"cTrader: {m.get('payload', {}).get('errorCode')}")
            if m.get("clientMsgId") == mid and m.get("payloadType") == kind + 1:
                return m.get("payload", {})
        raise TimeoutError("پاسخ cTrader نرسید")

    def _symbol(self, sid):
        if sid not in self._cache:
            self._cache[sid] = self._call(SYMBOL, {"symbolId": [sid]})["symbol"][0]
        return self._cache[sid]

    def candles(self, symbol, tf, n):
        now = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
        res = self._call(BARS, {"symbolId": self._symbols[symbol], "period": PERIOD[tf], "toTimestamp": now,
                                "fromTimestamp": now - (n * TF_MINUTES[tf] + 4 * 1440) * 60000})
        out = []
        for b in sorted(res.get("trendbar", []), key=lambda b: int(b["utcTimestampInMinutes"])):
            low = int(b["low"])
            o, h, c = (low + int(b.get(k, 0)) for k in ("deltaOpen", "deltaHigh", "deltaClose"))
            t = dt.datetime.fromtimestamp(int(b["utcTimestampInMinutes"]) * 60, dt.timezone.utc)
            out.append((t, (o / 1e5, h / 1e5, low / 1e5, c / 1e5)))
        return out[-n:]

    def spec(self, symbol):
        s = self._symbol(self._symbols[symbol]); lot = int(s["lotSize"])
        return {"contract_size": lot / 100, "lot_min": int(s["minVolume"]) / lot, "lot_step": int(s["stepVolume"]) / lot,
                "lot_max": int(s["maxVolume"]) / lot, "pip_size": 10 ** -int(s["pipPosition"])}

    def account(self):
        tr = self._call(TRADER, {})["trader"]
        balance = int(tr["balance"]) / 10 ** int(tr.get("moneyDigits", 2))
        names = {int(a["assetId"]): a["name"] for a in self._call(ASSETS, {})["asset"]}
        pnl = self._call(PNL, {})
        float_pnl = sum(int(p["netUnrealizedPnL"]) for p in pnl.get("positionUnrealizedPnL", [])) / 10 ** int(pnl.get("moneyDigits", 2))
        ids = {v: k for k, v in self._symbols.items()}
        rec = self._call(RECONCILE, {})
        ps = []
        for p in rec.get("position", []):
            td = p["tradeData"]
            ps.append(Position(ids.get(int(td["symbolId"]), "?"), "buy" if td["tradeSide"] in (1, "BUY") else "sell",
                               int(td["volume"]) / 100, float(p.get("price", 0)), p.get("stopLoss")))
        for o in rec.get("order", []):       # سفارش در انتظار = ریسک نامعلوم
            ps.append(Position("?", "buy", 0, 0, None))
        return Account(balance, balance + float_pnl, names.get(int(tr["depositAssetId"]), "?"), tuple(ps))
