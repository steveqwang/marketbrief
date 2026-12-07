"""Market data provider interface.

Providers return raw facts (daily bars, news). Derived numbers such as returns and volatility
are computed in exactly one place (``marketbrief.metrics``), so the agent and the fact
checker always agree on what a number means.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel


class Bar(BaseModel):
    date: str  # ISO date, YYYY-MM-DD
    open: float
    high: float
    low: float
    close: float
    volume: int


class NewsItem(BaseModel):
    id: str
    symbol: str
    published_at: str  # ISO 8601
    source: str
    title: str
    url: str | None = None
    summary: str | None = None


class UnknownSymbolError(LookupError):
    pass


class Provider(Protocol):
    name: str

    async def bars(self, symbol: str, days: int) -> list[Bar]:
        """Most recent ``days`` daily bars, oldest first. Raises UnknownSymbolError."""
        ...

    async def news(self, symbol: str, limit: int) -> list[NewsItem]:
        """Most recent news, newest first. Unknown symbols raise UnknownSymbolError."""
        ...

    def company_name(self, symbol: str) -> str | None: ...
