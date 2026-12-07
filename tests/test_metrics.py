import pytest

from marketbrief.metrics import quote_from_bars
from marketbrief.providers.base import Bar


def bars(closes):
    return [
        Bar(date=f"2026-01-{i + 1:02d}", open=c, high=c, low=c, close=c, volume=100)
        for i, c in enumerate(closes)
    ]


def test_daily_change_and_returns():
    q = quote_from_bars("abc", bars([100, 101, 102, 103, 104, 105, 110]), "ABC Co")
    assert q.symbol == "ABC"
    assert q.close == 110 and q.prev_close == 105
    assert q.change == 5 and q.change_pct == 4.76
    assert q.return_5d_pct == round((110 / 101 - 1) * 100, 2)
    assert q.return_20d_pct is None and q.volatility_20d_pct is None


def test_volatility_needs_21_closes_and_is_annualized():
    flat = quote_from_bars("X", bars([100.0] * 21))
    assert flat.volatility_20d_pct == 0.0
    zigzag = quote_from_bars("X", bars([100, 101] * 11))
    assert zigzag.volatility_20d_pct is not None and zigzag.volatility_20d_pct > 10


def test_too_few_bars():
    with pytest.raises(ValueError):
        quote_from_bars("X", bars([100]))
