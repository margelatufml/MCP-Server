"""
Traced MCP Tools
Wraps MCP tools with Langfuse tracing for better observability.
Each MCP server appears as a separate service in traces.
"""

import os
import logging
import time
import uuid
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from langfuse import Langfuse

logger = logging.getLogger(__name__)

# MCP Server mapping based on tool names
TOOL_SERVER_MAPPING = {
    # Vega-Lite MCP Server tools
    "save_data": "mcp-vegalite",
    "list_datasets": "mcp-vegalite",
    "get_dataset": "mcp-vegalite",
    "visualize_data": "mcp-vegalite",
    "create_chart": "mcp-vegalite",
    "delete_dataset": "mcp-vegalite",
    "load_csv_for_chart": "mcp-vegalite",

    # Python Executor MCP Server tools
    "execute_python": "mcp-python-executor",
    "load_csv_to_namespace": "mcp-python-executor",
    "get_variable": "mcp-python-executor",
    "list_variables": "mcp-python-executor",
    "clear_namespace": "mcp-python-executor",

    # Pipeline Designer MCP Server tools
    "load_csv": "mcp-pipeline",
    "load_json": "mcp-pipeline",
    "describe_data": "mcp-pipeline",
    "filter_data": "mcp-pipeline",
    "transform_column": "mcp-pipeline",
    "add_computed_column": "mcp-pipeline",
    "aggregate_data": "mcp-pipeline",
    "join_dataframes": "mcp-pipeline",
    "sort_data": "mcp-pipeline",
    "handle_missing_values": "mcp-pipeline",
    "export_data": "mcp-pipeline",
    "preprocess_for_ml": "mcp-pipeline",
    "train_model": "mcp-pipeline",
    "predict": "mcp-pipeline",
    "evaluate_model": "mcp-pipeline",
    "list_dataframes": "mcp-pipeline",
    "list_models": "mcp-pipeline",
    "get_dataframe_preview": "mcp-pipeline",
}

# Global Langfuse client
_langfuse: Langfuse | None = None


def get_langfuse() -> Langfuse | None:
    """Get or create a Langfuse client."""
    global _langfuse

    if _langfuse is not None:
        return _langfuse

    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    if not secret_key or not public_key:
        logger.warning("Langfuse credentials not found, tracing disabled")
        return None

    try:
        _langfuse = Langfuse(
            secret_key=secret_key,
            public_key=public_key,
            host=host
        )
        logger.info(f"Langfuse client initialized for MCP tracing")
        return _langfuse
    except Exception as e:
        logger.error(f"Failed to create Langfuse client: {e}")
        return None


def get_server_for_tool(tool_name: str) -> str:
    """Determine which MCP server a tool belongs to."""
    return TOOL_SERVER_MAPPING.get(tool_name, "mcp-unknown")


class TracedToolWrapper:
    """
    Wraps MCP tools to add Langfuse tracing.
    Each tool execution creates a span in Langfuse.
    """

    def __init__(self, tools: list[BaseTool], session_id: str | None = None):
        """
        Initialize the traced tool wrapper.

        Args:
            tools: List of MCP tools to wrap.
            session_id: Optional session ID for tracing context.
        """
        self.original_tools = tools
        self.session_id = session_id
        self.langfuse = get_langfuse()
        self.traced_tools = self._wrap_tools()

    def _wrap_tools(self) -> list[BaseTool]:
        """Wrap all tools with tracing."""
        wrapped = []
        for tool in self.original_tools:
            wrapped.append(self._wrap_single_tool(tool))
        return wrapped

    def _wrap_single_tool(self, tool: BaseTool) -> BaseTool:
        """Wrap a single tool with Langfuse tracing."""
        server_name = get_server_for_tool(tool.name)
        original_func = tool.func if hasattr(tool, 'func') else tool._run
        original_afunc = tool.coroutine if hasattr(tool, 'coroutine') else (
            tool._arun if hasattr(tool, '_arun') else None
        )

        langfuse = self.langfuse
        session_id = self.session_id
        tool_name = tool.name

        def traced_sync_func(*args, **kwargs):
            """Synchronous traced tool execution."""
            start_time = time.time()
            trace_id = str(uuid.uuid4())[:8]
            span = None

            # Prepare input for logging
            input_data = {k: str(v)[:500] for k, v in kwargs.items()}

            # Log tool call
            logger.info(f"[{trace_id}] MCP Tool Call: {server_name}/{tool_name}")

            try:
                # Create Langfuse trace + span (v2 API)
                if langfuse:
                    trace = langfuse.trace(
                        name=f"MCP Tool: {tool_name}",
                        session_id=session_id,
                        input=input_data,
                        tags=[server_name, "mcp-tool", tool_name],
                        metadata={
                            "mcp_server": server_name,
                            "tool_name": tool_name,
                        }
                    )
                    span = trace.span(
                        name=f"{server_name}/{tool_name}",
                        input=input_data,
                    )

                # Execute the original function
                result = original_func(*args, **kwargs)

                duration = time.time() - start_time

                # Check if the tool result itself indicates failure
                tool_failed = (
                    isinstance(result, dict)
                    and result.get("success") is False
                )
                if tool_failed:
                    err_msg = result.get("error", "unknown tool-level error")
                    logger.warning(
                        f"[{trace_id}] MCP Tool Returned Error: {tool_name} "
                        f"({duration*1000:.2f}ms) - {err_msg[:200]}"
                    )
                else:
                    logger.info(f"[{trace_id}] MCP Tool Success: {tool_name} ({duration*1000:.2f}ms)")

                # End span reflecting actual tool outcome
                if span:
                    span.end(
                        output=str(result)[:2000] if result else None,
                        level="ERROR" if tool_failed else "DEFAULT",
                        status_message=result.get("error", "")[:500] if tool_failed else "success"
                    )

                return result

            except Exception as e:
                duration = time.time() - start_time
                logger.error(f"[{trace_id}] MCP Tool Error: {tool_name} - {str(e)}")

                # End span with error
                if span:
                    span.end(
                        level="ERROR",
                        status_message=str(e)
                    )
                raise

            finally:
                if langfuse:
                    try:
                        langfuse.flush()
                    except Exception:
                        pass

        async def traced_async_func(*args, **kwargs):
            """Asynchronous traced tool execution."""
            start_time = time.time()
            trace_id = str(uuid.uuid4())[:8]
            span = None

            # Prepare input for logging
            input_data = {k: str(v)[:500] for k, v in kwargs.items()}

            # Log tool call
            logger.info(f"[{trace_id}] MCP Tool Call: {server_name}/{tool_name}")

            try:
                # Create Langfuse trace + span (v2 API)
                if langfuse:
                    trace = langfuse.trace(
                        name=f"MCP Tool: {tool_name}",
                        session_id=session_id,
                        input=input_data,
                        tags=[server_name, "mcp-tool", tool_name],
                        metadata={
                            "mcp_server": server_name,
                            "tool_name": tool_name,
                        }
                    )
                    span = trace.span(
                        name=f"{server_name}/{tool_name}",
                        input=input_data,
                    )

                # Execute the original async function
                if original_afunc:
                    result = await original_afunc(*args, **kwargs)
                else:
                    result = original_func(*args, **kwargs)

                duration = time.time() - start_time

                # Check if the tool result itself indicates failure
                tool_failed = (
                    isinstance(result, dict)
                    and result.get("success") is False
                )
                if tool_failed:
                    err_msg = result.get("error", "unknown tool-level error")
                    logger.warning(
                        f"[{trace_id}] MCP Tool Returned Error: {tool_name} "
                        f"({duration*1000:.2f}ms) - {err_msg[:200]}"
                    )
                else:
                    logger.info(f"[{trace_id}] MCP Tool Success: {tool_name} ({duration*1000:.2f}ms)")

                # End span reflecting actual tool outcome
                if span:
                    span.end(
                        output=str(result)[:2000] if result else None,
                        level="ERROR" if tool_failed else "DEFAULT",
                        status_message=result.get("error", "")[:500] if tool_failed else "success"
                    )

                return result

            except Exception as e:
                duration = time.time() - start_time
                logger.error(f"[{trace_id}] MCP Tool Error: {tool_name} - {str(e)}")

                # End span with error
                if span:
                    span.end(
                        level="ERROR",
                        status_message=str(e)
                    )
                raise

            finally:
                if langfuse:
                    try:
                        langfuse.flush()
                    except Exception:
                        pass

        # Create a new StructuredTool with the traced function
        traced_tool = StructuredTool(
            name=tool.name,
            description=tool.description,
            func=traced_sync_func,
            coroutine=traced_async_func if original_afunc else None,
            args_schema=tool.args_schema if hasattr(tool, 'args_schema') else None,
        )

        return traced_tool

    def get_tools(self) -> list[BaseTool]:
        """Get the list of traced tools."""
        return self.traced_tools


def wrap_tools_with_tracing(
    tools: list[BaseTool],
    session_id: str | None = None
) -> list[BaseTool]:
    """
    Convenience function to wrap MCP tools with Langfuse tracing.

    Args:
        tools: List of MCP tools to wrap.
        session_id: Optional session ID for tracing context.

    Returns:
        List of traced tools.
    """
    wrapper = TracedToolWrapper(tools, session_id)
    return wrapper.get_tools()
