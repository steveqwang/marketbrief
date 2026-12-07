"""What the agent actually saw. Built from tool results, consumed by the checker and renderer."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Evidence:
    quotes: dict[str, dict[str, Any]] = field(default_factory=dict)
    news: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    closes: dict[str, list[float]] = field(default_factory=dict)

    def record(self, tool: str, args: dict[str, Any], result_text: str) -> None:
        """Fold one gateway result (agentgate's JSON envelope) into the evidence."""
        try:
            payload = json.loads(result_text)
        except json.JSONDecodeError:
            return
        sym = str(args.get("symbol", "")).upper()
        if payload.get("outcome") != "ok":
            if sym and payload.get("status_code") == 404:
                self.errors[sym] = "unknown symbol"
            elif sym:
                self.errors[sym] = payload.get("message", "error")
            return
        data = payload.get("data")
        if tool == "get_quote" and isinstance(data, dict):
            self._quote(data)
        elif tool == "get_market_summary" and isinstance(data, dict):
            for q in data.get("quotes", []):
                self._quote(q)
            for s, err in (data.get("errors") or {}).items():
                self.errors[s.upper()] = str(err)
        elif tool == "get_news" and isinstance(data, list):
            bucket = self.news.setdefault(sym, {})
            for item in data:
                bucket[item["id"]] = item
        elif tool == "get_history" and isinstance(data, list):
            self.closes[sym] = [b["close"] for b in data]

    def _quote(self, q: dict[str, Any]) -> None:
        sym = q["symbol"].upper()
        self.quotes[sym] = q
        self.errors.pop(sym, None)

    def numbers_for(self, symbol: str) -> set[float]:
        """Every number the agent may legitimately state about ``symbol``."""
        sym = symbol.upper()
        out: set[float] = set()
        q = self.quotes.get(sym, {})
        for key in (
            "close",
            "prev_close",
            "change",
            "change_pct",
            "return_5d_pct",
            "return_20d_pct",
            "volatility_20d_pct",
        ):
            v = q.get(key)
            if isinstance(v, (int, float)):
                out.add(float(v))
                out.add(abs(float(v)))
        out.update(self.closes.get(sym, []))
        return out
