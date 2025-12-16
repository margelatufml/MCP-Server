"""
MCP Client Configuration
Sets up connections to MCP servers using langchain-mcp-adapters.
"""

import os
import logging
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

logger = logging.getLogger(__name__)


def get_mcp_server_config() -> dict[str, dict[str, Any]]:
    """
    Get MCP server configuration from environment variables.

    Returns:
        Dictionary of server configurations for MultiServerMCPClient.
    """
    return {
        "vegalite": {
            "transport": "sse",
            "url": os.getenv("MCP_VEGALITE_URL", "http://mcp-vegalite:8001/sse"),
        },
        "python_executor": {
            "transport": "sse",
            "url": os.getenv("MCP_PYTHON_EXECUTOR_URL", "http://mcp-python-executor:8002/sse"),
        },
        "pipeline": {
            "transport": "sse",
            "url": os.getenv("MCP_PIPELINE_URL", "http://mcp-pipeline:8003/sse"),
        },
    }


async def create_mcp_client() -> MultiServerMCPClient:
    """
    Create and configure the MCP client for multiple servers.

    Returns:
        Configured MultiServerMCPClient instance.
    """
    config = get_mcp_server_config()
    logger.info(f"Creating MCP client with servers: {list(config.keys())}")

    client = MultiServerMCPClient(config)
    return client


async def get_mcp_tools(client: MultiServerMCPClient | None = None) -> list:
    """
    Get all available tools from MCP servers.

    Args:
        client: Optional existing client. Creates new one if not provided.

    Returns:
        List of LangChain-compatible tools from all MCP servers.
    """
    if client is None:
        client = await create_mcp_client()

    try:
        tools = await client.get_tools()
        logger.info(f"Loaded {len(tools)} tools from MCP servers")

        # Log tool names for debugging
        for tool in tools:
            logger.debug(f"Available tool: {tool.name}")

        return tools

    except Exception as e:
        logger.error(f"Failed to load MCP tools: {e}")
        return []


class MCPToolManager:
    """
    Manager class for MCP tools with lifecycle management.

    Usage:
        async with MCPToolManager() as manager:
            tools = await manager.get_tools()
            # Use tools in agent
    """

    def __init__(self, server_config: dict[str, dict[str, Any]] | None = None):
        """
        Initialize the tool manager.

        Args:
            server_config: Optional custom server configuration.
        """
        self.server_config = server_config or get_mcp_server_config()
        self.client: MultiServerMCPClient | None = None
        self._tools: list | None = None

    async def __aenter__(self):
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.disconnect()

    async def connect(self):
        """Establish connection to MCP servers."""
        self.client = MultiServerMCPClient(self.server_config)
        logger.info("Connected to MCP servers")

    async def disconnect(self):
        """Disconnect from MCP servers."""
        self.client = None
        self._tools = None
        logger.info("Disconnected from MCP servers")

    async def get_tools(self, refresh: bool = False) -> list:
        """
        Get tools from all connected MCP servers.

        Args:
            refresh: Force refresh of tool list.

        Returns:
            List of available tools.
        """
        if self._tools is None or refresh:
            if self.client is None:
                await self.connect()
            self._tools = await self.client.get_tools()

        return self._tools

    async def get_tools_by_server(self) -> dict[str, list]:
        """
        Get tools organized by server.

        Returns:
            Dictionary mapping server names to their tools.
        """
        tools = await self.get_tools()

        # Group tools by server (using naming convention)
        tools_by_server: dict[str, list] = {
            "vegalite": [],
            "python_executor": [],
            "pipeline": [],
            "unknown": []
        }

        for tool in tools:
            # Try to determine server from tool name
            tool_name = tool.name.lower()
            if "visual" in tool_name or "chart" in tool_name or "vega" in tool_name:
                tools_by_server["vegalite"].append(tool)
            elif "python" in tool_name or "exec" in tool_name or "code" in tool_name:
                tools_by_server["python_executor"].append(tool)
            elif any(kw in tool_name for kw in ["csv", "data", "model", "train", "transform", "filter"]):
                tools_by_server["pipeline"].append(tool)
            else:
                tools_by_server["unknown"].append(tool)

        return tools_by_server

    def get_tool_descriptions(self) -> str:
        """
        Get formatted descriptions of all available tools.

        Returns:
            Formatted string of tool descriptions.
        """
        if self._tools is None:
            return "No tools loaded. Call get_tools() first."

        descriptions = []
        for tool in self._tools:
            desc = f"- {tool.name}: {tool.description[:100]}..."
            descriptions.append(desc)

        return "\n".join(descriptions)
