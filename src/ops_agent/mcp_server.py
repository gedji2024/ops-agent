"""MCP server exposing runbook search to any MCP client. Read-only: no action tool is exposed.

Run: python -m ops_agent.mcp_server
"""
from __future__ import annotations

try:  # MCP SDK 2.x
    from mcp.server.mcpserver import MCPServer as Server
except ImportError:  # MCP SDK 1.x
    from mcp.server.fastmcp import FastMCP as Server

from .rag import RunbookIndex, fastembed_embedder

server = Server("ops-agent-runbooks")
_index: RunbookIndex | None = None


@server.tool()
def search_runbooks(query: str) -> str:
    """Search incident runbooks from a description of the symptoms."""
    global _index
    _index = _index or RunbookIndex(fastembed_embedder())
    return "\n---\n".join(_index.full[r] for r, _ in _index.search(query))


if __name__ == "__main__":
    server.run()
