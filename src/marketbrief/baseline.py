"""A deterministic, template-based "model". No LLM, no API key.

It drives the same tools through the same loop and its output goes through the same checker,
so it doubles as an offline demo and as the floor every real model must beat in the evals.
"""

from __future__ import annotations

import json
from typing import Any

from marketbrief.agent import ModelTurn
from marketbrief.evidence import Evidence


def _direction(pct: float) -> str:
    if pct > 0.05:
        return "rose"
    if pct < -0.05:
        return "fell"
    return "was little changed"


class BaselineModel:
    name = "baseline"

    async def create(self, *, system, tools, messages) -> ModelTurn:
        symbols = [s.strip() for s in messages[0]["content"].split(":", 1)[1].split(",")]
        evidence = Evidence()
        calls: dict[str, tuple[str, dict[str, Any]]] = {}
        for m in messages[1:]:
            for b in m["content"] if isinstance(m["content"], list) else []:
                if b.get("type") == "tool_use":
                    calls[b["id"]] = (b["name"], b["input"])
                elif b.get("type") == "tool_result" and b["tool_use_id"] in calls:
                    evidence.record(*calls[b["tool_use_id"]], b["content"])

        step = sum(1 for m in messages if m["role"] == "assistant")
        if step == 0:
            blocks = [_use("t0", "get_market_summary", symbols=",".join(symbols))]
        elif step == 1:
            blocks = [
                _use(f"n{i}", "get_news", symbol=s, limit=3) for i, s in enumerate(evidence.quotes)
            ] or [_text(_report(evidence, symbols))]
        else:
            blocks = [_text(_report(evidence, symbols))]
        stop = "tool_use" if blocks[0]["type"] == "tool_use" else "end_turn"
        return ModelTurn(raw_content=blocks, blocks=blocks, stop_reason=stop)


def _use(id_: str, name: str, **args: Any) -> dict[str, Any]:
    return {"type": "tool_use", "id": id_, "name": name, "input": args}


def _text(obj: dict[str, Any]) -> dict[str, Any]:
    return {"type": "text", "text": json.dumps(obj)}


def _report(ev: Evidence, symbols: list[str]) -> dict[str, Any]:
    briefs = []
    for sym, q in ev.quotes.items():
        news = list(ev.news.get(sym, {}).values())[:1]
        move = _direction(q["change_pct"])
        if move != "was little changed":
            move += f" {abs(q['change_pct']):.2f}%"
        summary = f"{sym} {move} to close at {q['close']:.2f}."
        if q.get("return_20d_pct") is not None:
            summary += f" Over 20 sessions it moved {q['return_20d_pct']:+.2f}%."
        if news:
            summary += f' Latest headline from {news[0]["source"]}: "{news[0]["title"]}".'
        briefs.append(
            {
                "symbol": sym,
                "summary": summary,
                "key_figures": [
                    {"metric": "close", "value": q["close"]},
                    {"metric": "change_pct", "value": q["change_pct"]},
                ],
                "news_ids": [n["id"] for n in news],
                "watch": "Whether the move holds into the next session.",
            }
        )
    best = max(ev.quotes.values(), key=lambda q: q["change_pct"], default=None)
    worst = min(ev.quotes.values(), key=lambda q: q["change_pct"], default=None)
    overview = (
        f"Best performer {best['symbol']} ({best['change_pct']:+.2f}%), "
        f"weakest {worst['symbol']} ({worst['change_pct']:+.2f}%)."
        if best and worst
        else "No market data was available."
    )
    return {
        "headline": f"Daily brief for {len(ev.quotes)} of {len(symbols)} symbols.",
        "overview": overview,
        "symbols": briefs,
        "unavailable": [
            {"symbol": s.upper(), "reason": ev.errors.get(s.upper(), "no data")}
            for s in symbols
            if s.upper() not in ev.quotes
        ],
    }
