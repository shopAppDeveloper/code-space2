"""رابط فقط‌خواندنی بروکر. هیچ متدی برای سفارش وجود ندارد."""
from dataclasses import dataclass

TF_MINUTES = {"M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240}

@dataclass(frozen=True)
class Position:
    symbol: str; side: str; units: float; entry: float; stop: float | None

@dataclass(frozen=True)
class Account:
    balance: float; equity: float; currency: str; positions: tuple
