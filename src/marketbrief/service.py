"""Read-only market data API. The agent never calls this directly: it sits behind agentgate."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query

from marketbrief.metrics import Quote, quote_from_bars
from marketbrief.providers.base import Bar, NewsItem, Provider, UnknownSymbolError

HISTORY_FOR_METRICS = 25  # enough bars for 20-day return and volatility


def create_app(provider: Provider) -> FastAPI:
    app = FastAPI(
        title="marketbrief data service",
        version="0.1.0",
        description=f"Market data from the '{provider.name}' provider.",
    )

    async def _quote(symbol: str) -> Quote:
        try:
            bars = await provider.bars(symbol, HISTORY_FOR_METRICS)
        except UnknownSymbolError:
            raise HTTPException(404, f"unknown symbol {symbol!r}") from None
        except Exception as exc:
            raise HTTPException(502, f"provider error for {symbol}: {exc}") from exc
        try:
            return quote_from_bars(symbol, bars, provider.company_name(symbol))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get(
        "/symbols/{symbol}/quote",
        operation_id="getQuote",
        summary="Latest close, daily change, 5/20-day returns and 20-day volatility",
        response_model=Quote,
    )
    async def get_quote(symbol: str) -> Quote:
        return await _quote(symbol)

    @app.get(
        "/market/summary",
        operation_id="getMarketSummary",
        summary="Quotes for several symbols in one call",
        description=(
            "Comma-separated symbols. Symbols that fail are returned under 'errors' "
            "instead of failing the whole request."
        ),
    )
    async def get_market_summary(
        symbols: str = Query(..., description="Comma-separated, e.g. AAPL,MSFT"),
    ) -> dict:
        quotes, errors = [], {}
        for sym in [s.strip().upper() for s in symbols.split(",") if s.strip()]:
            try:
                quotes.append((await _quote(sym)).model_dump())
            except HTTPException as exc:
                errors[sym] = exc.detail
        return {"quotes": quotes, "errors": errors}

    @app.get(
        "/symbols/{symbol}/history",
        operation_id="getHistory",
        summary="Daily OHLCV bars, oldest first",
        response_model=list[Bar],
    )
    async def get_history(symbol: str, days: int = Query(20, ge=2, le=60)) -> list[Bar]:
        try:
            return await provider.bars(symbol, days)
        except UnknownSymbolError:
            raise HTTPException(404, f"unknown symbol {symbol!r}") from None
        except Exception as exc:
            raise HTTPException(502, f"provider error for {symbol}: {exc}") from exc

    @app.get(
        "/symbols/{symbol}/news",
        operation_id="getNews",
        summary="Recent headlines. Cite items by their 'id'.",
        response_model=list[NewsItem],
    )
    async def get_news(symbol: str, limit: int = Query(5, ge=1, le=10)) -> list[NewsItem]:
        try:
            return await provider.news(symbol, limit)
        except UnknownSymbolError:
            raise HTTPException(404, f"unknown symbol {symbol!r}") from None
        except Exception as exc:
            raise HTTPException(502, f"provider error for {symbol}: {exc}") from exc

    return app
