"""Wire it together: data service -> agentgate (policy, audit) -> MCP -> agent loop.

Everything runs in one process: the FastAPI service is mounted through httpx's ASGI transport
and the MCP client talks to agentgate's server in memory. The agent sees exactly the tools the
gateway's ``analyst`` role allows, and every call lands in agentgate's audit log.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from agentgate.approvals import ApprovalStore
from agentgate.audit import AuditLog
from agentgate.executor import AuthConfig, Executor
from agentgate.gateway import Gateway
from agentgate.openapi import parse_operations
from agentgate.policy import Policy
from agentgate.server import build_server
from mcp import Client

from marketbrief.agent import BriefResult, ModelClient, run_agent
from marketbrief.providers import Provider
from marketbrief.service import create_app

POLICY = {"roles": {"analyst": {"allow": ["get_*"], "max_risk": "read"}}}


class McpTools:
    """The agent's view of tools: an MCP client session, converted to Messages API tool defs."""

    def __init__(self, client: Client):
        self._client = client

    async def list_tools(self) -> list[dict[str, Any]]:
        listed = (await self._client.list_tools()).tools
        return [
            {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
            for t in listed
        ]

    async def call(self, name: str, args: dict[str, Any]) -> tuple[str, bool]:
        result = await self._client.call_tool(name, args)
        text = "".join(getattr(c, "text", "") for c in result.content)
        return text, bool(result.is_error)


def build_gateway(provider: Provider, audit_path: str | Path | None = None) -> Gateway:
    app = create_app(provider)
    executor = Executor(
        "http://marketdata",
        AuthConfig(),
        client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://marketdata"),
        max_retries=1,
        backoff_base=0.05,
    )
    return Gateway(
        operations=parse_operations(app.openapi()),
        policy=Policy.from_dict(POLICY),
        executor=executor,
        approvals=ApprovalStore(":memory:"),
        audit=AuditLog(str(audit_path) if audit_path else None),
        role="analyst",
    )


@asynccontextmanager
async def tool_session(provider: Provider, audit_path: str | Path | None = None):
    gateway = build_gateway(provider, audit_path)
    async with Client(build_server(gateway, name="marketdata")) as client:
        yield McpTools(client)


async def brief(
    model: ModelClient, provider: Provider, symbols: list[str], audit_path: str | Path | None = None
) -> BriefResult:
    async with tool_session(provider, audit_path) as tools:
        return await run_agent(model, tools, symbols)


def result_to_json(result: BriefResult) -> str:
    return json.dumps(
        {
            "ok": result.ok,
            "error": result.error,
            "issues": [str(i) for i in result.issues],
            "stats": result.stats.__dict__,
            "report": result.report.model_dump() if result.report else None,
        },
        indent=2,
    )
