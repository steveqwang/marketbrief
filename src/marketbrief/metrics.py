"""Derived market metrics. The single source of truth for every number in a brief."""

from __future__ import annotations

import math
import statistics

from pydantic import BaseModel

from marketbrief.providers.base import Bar


class Quote(BaseModel):
    symbol: str
    name: str | None
    date: str
    close: float
    prev_close: float
    change: float
    change_pct: float
    return_5d_pct: float | None
    return_20d_pct: float | None
    volatility_20d_pct: float | None  # annualized, from daily close-to-close returns
    volume: int


def _pct(new: float, old: float) -> float:
    return round((new / old - 1) * 100, 2)


def quote_from_bars(symbol: str, bars: list[Bar], name: str | None = None) -> Quote:
    if len(bars) < 2:
        raise ValueError(f"need at least 2 bars for {symbol}, got {len(bars)}")
    last, prev = bars[-1], bars[-2]
    closes = [b.close for b in bars]

    def ret(n: int) -> float | None:
        return _pct(closes[-1], closes[-1 - n]) if len(closes) > n else None

    vol = None
    if len(closes) >= 21:
        daily = [closes[i] / closes[i - 1] - 1 for i in range(len(closes) - 20, len(closes))]
        vol = round(statistics.stdev(daily) * math.sqrt(252) * 100, 2)

    return Quote(
        symbol=symbol.upper(),
        name=name,
        date=last.date,
        close=round(last.close, 2),
        prev_close=round(prev.close, 2),
        change=round(last.close - prev.close, 2),
        change_pct=_pct(last.close, prev.close),
        return_5d_pct=ret(5),
        return_20d_pct=ret(20),
        volatility_20d_pct=vol,
        volume=last.volume,
    )
