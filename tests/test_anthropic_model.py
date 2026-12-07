"""The request AnthropicModel sends, checked against a mocked API (no key, no network)."""

import json

import anthropic
import httpx2 as httpx  # the anthropic SDK ships its own httpx fork

from marketbrief.agent import AnthropicModel
from marketbrief.report import REPORT_SCHEMA


async def test_request_shape_and_turn_parsing():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=RESPONSE)

    client = anthropic.AsyncAnthropic(
        api_key="test-key", http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    model = AnthropicModel(client=client)
    tools = [{"name": "get_quote", "description": "q", "input_schema": {"type": "object"}}]
    turn = await model.create(
        system="sys", tools=tools, messages=[{"role": "user", "content": "Symbols: AAPL"}]
    )

    request = seen[-1]
    assert request.url.path == "/v1/messages"
    body = json.loads(request.content)
    assert body["model"] == "claude-opus-5-5"
    assert "thinking" not in body  # always on for this model; depth is set by effort
    assert body["output_config"]["effort"] == "high"
    assert body["output_config"]["format"] == {"type": "json_schema", "schema": REPORT_SCHEMA}
    assert body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in request.headers["anthropic-beta"]
    assert body["tools"] == tools

    assert turn.stop_reason == "tool_use"
    assert turn.blocks[0]["name"] == "get_quote"
    assert (turn.input_tokens, turn.output_tokens) == (120, 30)


RESPONSE = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude-opus-5-5",
    "content": [{"type": "tool_use", "id": "tu_1", "name": "get_quote", "input": {"symbol": "AAPL"}}],
    "stop_reason": "tool_use",
    "stop_sequence": None,
    "usage": {"input_tokens": 120, "output_tokens": 30},
}
