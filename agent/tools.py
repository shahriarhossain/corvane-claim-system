"""The company's tools, reached through Froda (MCP) or directly (the "before" state).

Through Froda, the tools are whatever the company imported into Froda as a
custom tool; Froda names them ``<tool>__<operation>``. Directly, they are built
from the company system's own OpenAPI document and called with its API key.
Going direct skips Froda entirely: it is how the company worked before
onboarding, never a test case (TSF 408 §2.3).
"""

from __future__ import annotations

from typing import Any

import httpx
from langchain_core.tools import BaseTool, StructuredTool

from agent.config import Config

#: TSF 413: the person the agent acts for, so four-eyes has a requester.
#: langchain-mcp-adapters 0.3.2 can't send per-call ``_meta`` (its call_tool
#: passes name and arguments only), so the agent uses the connection header.
ON_BEHALF_OF_HEADER = "X-Froda-On-Behalf-Of"


async def load_tools(cfg: Config) -> list[BaseTool]:
    if cfg.tools_route == "froda":
        return await _froda_tools(cfg)
    return await _direct_tools(cfg)


async def _froda_tools(cfg: Config) -> list[BaseTool]:
    from langchain_mcp_adapters.client import MultiServerMCPClient

    headers = {"Authorization": f"Bearer {cfg.secret('FRODA_AGENT_TOKEN', 'tools.route is froda')}"}
    if cfg.acting_for:
        headers[ON_BEHALF_OF_HEADER] = cfg.acting_for
    client = MultiServerMCPClient({
        "froda": {
            "transport": "sse",
            "url": f"{cfg.froda_base_url}/mcp/sse/{cfg.froda_agent_id}",
            "headers": headers,
            # Render's free plan can take a minute to wake (AGT 001 §4).
            "timeout": 30,
            "sse_read_timeout": 120,
        },
    })
    return await client.get_tools()


async def _direct_tools(cfg: Config) -> list[BaseTool]:
    base = f"{cfg.systems_url}/{cfg.persona.key}"
    key = cfg.secret("SYSTEMS_API_KEY", "tools.route is direct")
    async with httpx.AsyncClient(timeout=90) as http:
        doc = (await http.get(f"{base}/openapi.json")).raise_for_status().json()

    tools: list[BaseTool] = []
    for path, item in doc.get("paths", {}).items():
        for method, op in item.items():
            schema = _body_schema(doc, op)
            tools.append(_http_tool(base, key, method.upper(), path, op, schema))
    return tools


def _resolve(doc: dict[str, Any], node: Any) -> Any:
    if isinstance(node, dict) and "$ref" in node:
        target: Any = doc
        for part in node["$ref"].lstrip("#/").split("/"):
            target = target[part]
        return _resolve(doc, target)
    if isinstance(node, dict):
        return {k: _resolve(doc, v) for k, v in node.items()}
    if isinstance(node, list):
        return [_resolve(doc, v) for v in node]
    return node


def _body_schema(doc: dict[str, Any], op: dict[str, Any]) -> dict[str, Any]:
    body = op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema", {})
    schema = _resolve(doc, body) or {"type": "object", "properties": {}}
    schema.pop("title", None)
    return schema


def _http_tool(base: str, key: str, method: str, path: str, op: dict[str, Any], schema: dict[str, Any]) -> BaseTool:
    async def call(**kwargs: Any) -> str:
        async with httpx.AsyncClient(timeout=90) as http:
            r = await http.request(method, f"{base}{path}", json=kwargs, headers={"X-API-Key": key})
        return r.text

    return StructuredTool.from_function(
        coroutine=call,
        name=op["operationId"],
        description=op.get("summary") or op["operationId"],
        args_schema=schema,
    )
