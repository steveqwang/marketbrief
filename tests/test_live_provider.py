"""LiveProvider parsing against recorded-shape responses (the real services are not called)."""

import httpx
import pytest
import respx

from marketbrief.providers import LiveProvider, UnknownSymbolError
from marketbrief.providers.live import stooq_symbol

CSV = "Date,Open,High,Low,Close,Volume\n" + "\n".join(
    f"2026-11-{d:02d},{100 + d},{101 + d},{99 + d},{100.5 + d},{1000 * d}" for d in range(1, 31)
)
RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Headline one</title><link>https://example.com/1</link>
<pubDate>Fri, 04 Dec 2026 15:00:00 GMT</pubDate><source>Example Wire</source></item>
<item><title>Headline two</title><link>https://example.com/2</link></item>
</channel></rss>"""


def test_stooq_symbol():
    assert stooq_symbol("AAPL") == "aapl.us"
    assert stooq_symbol("7203.jp") == "7203.jp"


@respx.mock
async def test_bars_and_news():
    respx.get(url__startswith="https://stooq.com/").respond(200, text=CSV)
    respx.get(url__startswith="https://news.google.com/").respond(200, text=RSS)
    p = LiveProvider(client=httpx.AsyncClient())
    bars = await p.bars("AAPL", 25)
    assert len(bars) == 25 and bars[-1].date == "2026-11-30" and bars[-1].close == 130.5
    news = await p.news("AAPL", 5)
    assert [n.title for n in news] == ["Headline one", "Headline two"]
    assert news[0].source == "Example Wire" and news[0].published_at.startswith("2026-12-04")
    assert news[0].id != news[1].id


@respx.mock
async def test_no_data_is_unknown_symbol():
    respx.get(url__startswith="https://stooq.com/").respond(200, text="No data")
    with pytest.raises(UnknownSymbolError):
        await LiveProvider(client=httpx.AsyncClient()).bars("ZZZZ", 5)
