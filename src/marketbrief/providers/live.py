"""Live provider: daily bars from Stooq (CSV) and headlines from Google News (RSS).

Both are free and keyless, which suits a scheduled GitHub Actions job. Neither has an SLA,
so a failure surfaces as an error for that symbol rather than crashing the run. The agent
is expected to mark the symbol unavailable, and the fact checker verifies that it did.
"""

from __future__ import annotations

import csv
import hashlib
import io
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import httpx

from marketbrief.providers.base import Bar, NewsItem, UnknownSymbolError

STOOQ_URL = "https://stooq.com/q/d/l/?s={symbol}&i=d"
NEWS_URL = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"


def stooq_symbol(symbol: str) -> str:
    """AAPL -> aapl.us; symbols that already carry a market suffix pass through."""
    symbol = symbol.lower()
    return symbol if "." in symbol else f"{symbol}.us"


def news_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:10]


class LiveProvider:
    name = "live"

    def __init__(self, client: httpx.AsyncClient | None = None, timeout: float = 15.0) -> None:
        self._client = client or httpx.AsyncClient(
            timeout=timeout, headers={"User-Agent": "marketbrief/0.1"}, follow_redirects=True
        )

    def company_name(self, symbol: str) -> str | None:
        return None

    async def bars(self, symbol: str, days: int) -> list[Bar]:
        resp = await self._client.get(STOOQ_URL.format(symbol=stooq_symbol(symbol)))
        resp.raise_for_status()
        text = resp.text.strip()
        if not text or text.lower().startswith("no data") or "Date" not in text.splitlines()[0]:
            raise UnknownSymbolError(symbol)
        rows = list(csv.DictReader(io.StringIO(text)))
        bars = [
            Bar(
                date=r["Date"],
                open=float(r["Open"]),
                high=float(r["High"]),
                low=float(r["Low"]),
                close=float(r["Close"]),
                volume=int(float(r.get("Volume") or 0)),
            )
            for r in rows
            if r.get("Close") not in (None, "", "null")
        ]
        if not bars:
            raise UnknownSymbolError(symbol)
        return bars[-days:]

    async def news(self, symbol: str, limit: int) -> list[NewsItem]:
        query = quote_plus(f"{symbol} stock")
        resp = await self._client.get(NEWS_URL.format(query=query))
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        items: list[NewsItem] = []
        for item in root.iter("item"):
            link = (item.findtext("link") or "").strip()
            title = (item.findtext("title") or "").strip()
            if not link or not title:
                continue
            pub = item.findtext("pubDate")
            published = parsedate_to_datetime(pub).isoformat() if pub else ""
            items.append(
                NewsItem(
                    id=news_id(link),
                    symbol=symbol.upper(),
                    published_at=published,
                    source=(item.findtext("source") or "Google News").strip(),
                    title=title,
                    url=link,
                )
            )
            if len(items) >= limit:
                break
        return items
