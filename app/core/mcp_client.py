import os
import itertools
import requests

MCP_SERVER_URL = os.environ.get("MCP_SERVER_URL")
MCP_KB_TOOL = os.environ.get("MCP_KB_TOOL", "")

_id_counter = itertools.count(1)


def _rpc(method: str, params: dict | None = None) -> dict | None:
    if not MCP_SERVER_URL:
        return None
    payload = {
        "jsonrpc": "2.0",
        "id": next(_id_counter),
        "method": method,
        "params": params or {},
    }
    try:
        resp = requests.post(MCP_SERVER_URL, json=payload, timeout=10)
        if not resp.ok:
            return None
        return resp.json()
    except Exception:
        return None


def list_resources() -> list:
    result = _rpc("resources/list")
    if not result:
        return []
    return result.get("result", {}).get("resources", []) or []


def read_resource(uri: str) -> dict | None:
    result = _rpc("resources/read", {"uri": uri})
    if not result:
        return None
    return result.get("result")


def call_tool(name: str, arguments: dict | None = None) -> dict | None:
    result = _rpc("tools/call", {"name": name, "arguments": arguments or {}})
    if not result:
        return None
    return result.get("result")


def search_knowledge(query: str) -> list:
    if not MCP_KB_TOOL:
        return []
    result = call_tool(MCP_KB_TOOL, {"query": query})
    if not result:
        return []
    content = result.get("content")
    if isinstance(content, list):
        return content
    if isinstance(content, str):
        return [content]
    return []
