"""A provider backed by a JSON snapshot: deterministic, offline, used for tests and evals."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

from marketbrief.providers.base import Bar, NewsItem, UnknownSymbolError


class SnapshotProvider:
    name = "snapshot"

    def __init__(self, path: str | Path | None = None) -> None:
        text = (
            Path(path).read_text(encoding="utf-8")
            if path
            else resources.files("marketbrief.data").joinpath("snapshot.json").read_text("utf-8")
        )
        raw: dict[str, Any] = json.loads(text)
        self.as_of: str = raw["as_of"]
        self.synthetic: bool = bool(raw.get("synthetic", False))
        self._symbols: dict[str, dict[str, Any]] = {k.upper(): v for k, v in raw["symbols"].items()}

    def _get(self, symbol: str) -> dict[str, Any]:
        try:
            return self._symbols[symbol.upper()]
        except KeyError:
            raise UnknownSymbolError(symbol) from None

    def company_name(self, symbol: str) -> str | None:
        return self._symbols.get(symbol.upper(), {}).get("name")

    async def bars(self, symbol: str, days: int) -> list[Bar]:
        return [Bar(**b) for b in self._get(symbol)["bars"][-days:]]

    async def news(self, symbol: str, limit: int) -> list[NewsItem]:
        items = self._get(symbol).get("news", [])
        return [NewsItem(symbol=symbol.upper(), **n) for n in items[:limit]]
