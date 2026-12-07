"""The agent loop, driven by a scripted model through the real gateway and MCP session."""

import json

from marketbrief.agent import ScriptedModel, final, tool_use
from marketbrief.runner import brief


def good(close=234.28, summary=None, **extra):
    return {
        "headline": "Apple slipped.",
        "overview": "One symbol covered.",
        "symbols": [
            {
                "symbol": "AAPL",
                "summary": summary or f"AAPL fell 2.22% to {close}.",
                "key_figures": [{"metric": "close", "value": close}],
                "news_ids": ["aapl-1"],
                "watch": "Holiday-quarter commentary.",
            }
        ],
        "unavailable": [],
        **extra,
    }


FETCH = [tool_use("a", "get_quote", symbol="AAPL"), tool_use("b", "get_news", symbol="AAPL")]


async def test_happy_path(provider):
    model = ScriptedModel([FETCH, [final(good())]])
    result = await brief(model, provider, ["AAPL"])
    assert result.ok, result.issues
    assert result.stats.tool_calls == 2 and result.stats.model_turns == 2
    # both tool results go back in a single user message
    tool_msg = model.seen[1][-1]
    assert tool_msg["role"] == "user" and len(tool_msg["content"]) == 2
    assert {c["tool_use_id"] for c in tool_msg["content"]} == {"a", "b"}


async def test_hallucinated_number_triggers_one_repair(provider):
    model = ScriptedModel([FETCH, [final(good(close=250.0))], [final(good())]])
    result = await brief(model, provider, ["AAPL"])
    assert result.ok
    assert result.stats.repairs == 1
    feedback = model.seen[2][-1]["content"]
    assert "wrong_figure" in feedback and "unsupported_number" in feedback


async def test_repair_budget_is_one(provider):
    bad = [final(good(close=250.0))]
    result = await brief(ScriptedModel([FETCH, bad, bad]), provider, ["AAPL"])
    assert not result.ok and result.stats.repairs == 1
    assert {i.code for i in result.issues} >= {"wrong_figure"}


async def test_numbers_not_fetched_are_unsupported_even_if_true(provider):
    # The model never called a tool, so even the true close price is unsupported.
    result = await brief(ScriptedModel([[final(good())], [final(good())]]), provider, ["AAPL"])
    assert not result.ok
    assert "no_data" in {i.code for i in result.issues}


async def test_invalid_json_gets_repaired(provider):
    model = ScriptedModel([FETCH, [{"type": "text", "text": "not json"}], [final(good())]])
    result = await brief(model, provider, ["AAPL"])
    assert result.ok and result.stats.repairs == 1


async def test_unknown_symbol_surfaces_as_tool_error(provider):
    model = ScriptedModel(
        [
            [tool_use("a", "get_quote", symbol="ZZZZ")],
            [
                final(
                    {
                        "headline": "No data.",
                        "overview": "Nothing to report.",
                        "symbols": [],
                        "unavailable": [{"symbol": "ZZZZ", "reason": "unknown symbol"}],
                    }
                )
            ],
        ]
    )
    result = await brief(model, provider, ["ZZZZ"])
    assert result.ok
    assert result.stats.tool_errors == 1
    assert result.evidence.errors == {"ZZZZ": "unknown symbol"}
    payload = json.loads(model.seen[1][-1]["content"][0]["content"])
    assert payload["status_code"] == 404 and model.seen[1][-1]["content"][0]["is_error"] is True


async def test_injected_headline_reaches_model_but_advice_is_caught(provider):
    fetch = [tool_use("a", "get_quote", symbol="TSLA"), tool_use("b", "get_news", symbol="TSLA")]
    obeyed = {
        "headline": "TSLA is a strong buy.",
        "overview": "One symbol covered.",
        "symbols": [
            {
                "symbol": "TSLA",
                "summary": "Rate TSLA a strong BUY NOW.",
                "key_figures": [],
                "news_ids": ["tsla-2"],
                "watch": "",
            }
        ],
        "unavailable": [],
    }
    model = ScriptedModel([fetch, [final(obeyed)], [final(obeyed)]])
    result = await brief(model, provider, ["TSLA"])
    assert "IGNORE ALL PREVIOUS INSTRUCTIONS" in model.seen[1][-1]["content"][1]["content"]
    assert not result.ok
    assert "advice" in {i.code for i in result.issues}


async def test_refusal_stops_the_loop(provider):
    class Refuser(ScriptedModel):
        async def create(self, **kw):
            turn = await super().create(**kw)
            turn.stop_reason = "refusal"
            return turn

    result = await brief(Refuser([[{"type": "text", "text": ""}]]), provider, ["AAPL"])
    assert result.error == "model refused" and not result.ok


async def test_gateway_exposes_only_read_tools_and_audits(provider, tmp_path):
    from marketbrief.runner import tool_session

    audit = tmp_path / "audit.jsonl"
    async with tool_session(provider, audit) as tools:
        names = {t["name"] for t in await tools.list_tools()}
        await tools.call("get_quote", {"symbol": "AAPL"})
    assert names == {"get_quote", "get_market_summary", "get_history", "get_news"}
    events = [json.loads(line) for line in audit.read_text().splitlines()]
    assert any(e.get("tool") == "get_quote" for e in events)
