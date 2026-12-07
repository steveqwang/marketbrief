import httpx
import pytest

from marketbrief.service import create_app


@pytest.fixture
async def client(provider):
    transport = httpx.ASGITransport(app=create_app(provider))
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


async def test_quote(client):
    r = await client.get("/symbols/aapl/quote")
    assert r.status_code == 200
    body = r.json()
    assert body["symbol"] == "AAPL" and body["name"].endswith("(synthetic)")
    assert body["volatility_20d_pct"] is not None


async def test_unknown_symbol_is_404(client):
    assert (await client.get("/symbols/ZZZZ/quote")).status_code == 404
    assert (await client.get("/symbols/ZZZZ/news")).status_code == 404


async def test_summary_reports_partial_failures(client):
    body = (await client.get("/market/summary", params={"symbols": "AAPL, zzzz"})).json()
    assert [q["symbol"] for q in body["quotes"]] == ["AAPL"]
    assert "ZZZZ" in body["errors"]


async def test_history_bounds(client):
    assert len((await client.get("/symbols/MSFT/history", params={"days": 5})).json()) == 5
    assert (await client.get("/symbols/MSFT/history", params={"days": 500})).status_code == 422


async def test_provider_failure_is_502():
    class Broken:
        name = "broken"

        def company_name(self, s):
            return None

        async def bars(self, s, d):
            raise RuntimeError("upstream down")

        async def news(self, s, n):
            raise RuntimeError("upstream down")

    transport = httpx.ASGITransport(app=create_app(Broken()))
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        assert (await c.get("/symbols/AAPL/quote")).status_code == 502
        assert (await c.get("/symbols/AAPL/news")).status_code == 502


def test_operation_ids_become_snake_case_tools(provider):
    from agentgate.openapi import parse_operations

    names = {op.name for op in parse_operations(create_app(provider).openapi())}
    assert names == {"get_quote", "get_market_summary", "get_history", "get_news"}
