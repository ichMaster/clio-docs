"""An external agent as a test needs it: an MCP client that connects over HTTP with a token."""

import asyncio
from typing import Any

from mcp import Client
from mcp.client.oauth import BearerAuth


class ToolFailed(Exception):
    """The tool answered with an error. Its text is what the agent reads."""


class Agent:
    def __init__(self, address: str, token: str) -> None:
        self._address = f"{address}/mcp"
        self.token = token

    def call(self, tool: str, **arguments: Any) -> Any:
        return asyncio.run(self._call(tool, arguments))

    def tools(self) -> list[Any]:
        async def tools() -> list[Any]:
            async with Client(self._address, auth=BearerAuth(self.token)) as client:
                return (await client.list_tools()).tools

        return asyncio.run(tools())

    async def _call(self, tool: str, arguments: dict[str, Any]) -> Any:
        async with Client(self._address, auth=BearerAuth(self.token)) as client:
            result = await client.call_tool(tool, arguments)
        if result.is_error:
            text = result.content[0].text
            raise ToolFailed(text.removeprefix(f"Error executing tool {tool}: "))
        return result.structured_content
