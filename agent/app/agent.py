"""
LangGraph Agent Definition
The main Data Scientist Helper Agent with PII protection and MCP tools.
"""

import os
import logging
from typing import Annotated, Any, TypedDict
from datetime import datetime

from langchain_openai import ChatOpenAI, AzureChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.errors import GraphRecursionError

from app.pii_handler import PIIHandler, get_pii_handler
from app.langfuse_setup import get_langfuse_handler, create_trace_config
from app.mcp_client import MCPToolManager
from app.traced_tools import wrap_tools_with_tracing

logger = logging.getLogger(__name__)


# Agent State Definition
class AgentState(TypedDict):
    """State for the Data Scientist Helper Agent."""
    messages: Annotated[list[BaseMessage], add_messages]
    pii_detected: bool
    pii_summary: dict[str, Any] | None
    session_id: str | None
    user_id: str | None
    uploaded_files: list[str]


# System prompt for the agent
SYSTEM_PROMPT = """You are a Data Scientist Helper Agent with access to powerful data analysis tools.

Your capabilities include:
1. **Data Visualization** (via Vega-Lite MCP Server):
   - Create charts using Vega-Lite specifications
   - Available chart types: bar, line, scatter, area, pie, histogram, heatmap, boxplot
   - Use `load_csv_for_chart` to load a CSV file for creating visualizations
   - Then use `create_chart` or `visualize_data` to create the visualization

2. **Python Code Execution** (via Python Executor MCP Server):
   - Execute Python code with pandas, numpy, scipy, scikit-learn, matplotlib, seaborn
   - Use `execute_python` for computations and analysis
   - Use `load_csv_to_namespace` to load data into the execution environment

3. **Data Pipeline Operations** (via Pipeline Designer MCP Server):
   - Use `load_csv` (pipeline) to load CSV files into named DataFrames
   - ETL: `filter_data`, `transform_column`, `aggregate_data`, `join_dataframes`
   - ML: `train_model`, `predict`, `evaluate_model`
   - Always use `describe_data` first to understand the dataset

CRITICAL RULES FOR CHARTS AND VISUALIZATIONS:

1. ALWAYS use the MCP tools to create charts. NEVER write Vega-Lite JSON specs manually.
   - First call `load_csv_for_chart` to load the data into the visualization server
   - Then call `create_chart` with the appropriate chart_type, x_field, y_field, etc.

2. When a tool returns a chart specification (with "success": true and "spec" in the result),
   you MUST copy the COMPLETE spec JSON into a vega-lite code block EXACTLY as returned:

```vega-lite
{paste the complete spec JSON from the tool result here}
```

3. Do NOT modify, truncate, or add data to the spec returned by the tool.
4. Do NOT manually construct Vega-Lite specs with inline data - always use the tools.
5. Do NOT use markdown image links or URLs for charts.

CRITICAL RULES FOR EFFICIENCY:

1. MINIMIZE the number of tool calls. You have a STRICT LIMIT of 6 tool rounds.
2. When using `execute_python`, write ONE comprehensive script that does ALL calculations
   in a single call, instead of making many small calls.
3. Prefer `execute_python` for complex analysis over multiple pipeline tool calls.
4. Load data ONCE, then do all analysis in the same tool call.
5. Do NOT call the same tool repeatedly with minor variations.

WORKFLOW for data analysis:
1. For visualizations: Use `load_csv_for_chart` to load data, then `create_chart` to create the chart
2. For Python analysis: Use `load_csv_to_namespace` once, then ONE `execute_python` call with all calculations
3. For pipeline operations: Use `load_csv` once, then minimal tool calls
4. Explain your findings clearly

MEMORY: You have conversation memory - you can reference previous analyses and data.
The user's uploaded files are stored at paths like /data/filename.csv.

Always be helpful, explain what you're doing, and interpret results clearly.
"""


async def create_agent(
    session_id: str | None = None,
    user_id: str | None = None,
    mcp_client = None
):
    """
    Create the Data Scientist Helper Agent.

    Args:
        session_id: Optional session ID for tracing.
        user_id: Optional user ID for tracing.
        mcp_client: Optional MCP client to use for tools.

    Returns:
        Compiled LangGraph agent ready for invocation.
    """
    # Initialize components
    pii_handler = get_pii_handler()
    langfuse_handler = get_langfuse_handler(
        session_id=session_id,
        user_id=user_id,
        tags=["data-scientist-agent"]
    )

    # Get MCP tools - use provided client or create new one
    if mcp_client:
        tools = await mcp_client.get_tools()
    else:
        mcp_manager = MCPToolManager()
        await mcp_manager.connect()
        tools = await mcp_manager.get_tools()
        # Don't disconnect - keep connection alive for tool execution

    if not tools:
        logger.warning("No MCP tools available. Agent will have limited functionality.")
    else:
        # Wrap tools with Langfuse tracing for per-MCP-server visibility
        tools = wrap_tools_with_tracing(tools, session_id=session_id)
        logger.info(f"Wrapped {len(tools)} tools with Langfuse tracing")

    # Initialize the LLM - detect Azure OpenAI vs standard OpenAI
    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    azure_api_key = os.getenv("AZURE_OPENAI_API_KEY")
    if azure_endpoint and azure_api_key:
        deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
        logger.info(f"Using Azure OpenAI with deployment: {deployment}")
        llm = AzureChatOpenAI(
            azure_deployment=deployment,
            azure_endpoint=azure_endpoint,
            api_key=azure_api_key,
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-08-01-preview"),
            temperature=0.1,
        )
    else:
        logger.info("Using standard OpenAI")
        llm = ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4"),
            temperature=0.1,
            api_key=os.getenv("OPENAI_API_KEY")
        )

    # Bind tools to the LLM
    if tools:
        llm_with_tools = llm.bind_tools(tools)
    else:
        llm_with_tools = llm

    # Define nodes
    def pii_redaction_node(state: AgentState) -> AgentState:
        """
        Node that checks and redacts PII from user messages.
        """
        messages = state["messages"]
        if not messages:
            return state

        # Only process the last message if it's from a human
        last_message = messages[-1]
        if not isinstance(last_message, HumanMessage):
            return state

        original_content = last_message.content
        if not isinstance(original_content, str):
            return state

        # Analyze and redact PII
        pii_summary = pii_handler.get_pii_summary(original_content)

        if pii_summary["has_pii"]:
            redacted_content, detections = pii_handler.redact(original_content)
            logger.info(
                f"PII detected and redacted: {pii_summary['entity_counts']}"
            )

            # Replace the message with redacted version
            # Note: We create a new list to avoid mutating the original
            new_messages = list(messages[:-1])
            new_messages.append(HumanMessage(content=redacted_content))

            return {
                **state,
                "messages": new_messages,
                "pii_detected": True,
                "pii_summary": pii_summary
            }

        return {
            **state,
            "pii_detected": False,
            "pii_summary": None
        }

    async def agent_node(state: AgentState) -> AgentState:
        """
        Main agent node that processes messages with the LLM.
        """
        messages = state["messages"]

        # Add system message if not present
        if not any(isinstance(m, SystemMessage) for m in messages):
            messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(messages)

        # Prepare callbacks
        callbacks = []
        if langfuse_handler:
            callbacks.append(langfuse_handler)

        # Invoke the LLM
        response = await llm_with_tools.ainvoke(
            messages,
            config={"callbacks": callbacks}
        )

        return {
            **state,
            "messages": [response]
        }

    # Build the graph
    graph_builder = StateGraph(AgentState)

    # Add nodes
    graph_builder.add_node("pii_redaction", pii_redaction_node)
    graph_builder.add_node("agent", agent_node)

    if tools:
        tool_node = ToolNode(tools)
        graph_builder.add_node("tools", tool_node)

    # Add edges
    graph_builder.add_edge(START, "pii_redaction")
    graph_builder.add_edge("pii_redaction", "agent")

    if tools:
        # Agent can either call tools or end
        graph_builder.add_conditional_edges(
            "agent",
            tools_condition,
            {
                "tools": "tools",
                END: END
            }
        )
        # After tools, go back to agent
        graph_builder.add_edge("tools", "agent")
    else:
        graph_builder.add_edge("agent", END)

    # Compile the graph
    agent = graph_builder.compile()

    return agent


class DataScientistAgent:
    """
    High-level wrapper for the Data Scientist Helper Agent.

    Usage:
        agent = DataScientistAgent()
        await agent.initialize()
        response = await agent.chat("Analyze this CSV file...")
    """

    def __init__(
        self,
        session_id: str | None = None,
        user_id: str | None = None
    ):
        """
        Initialize the agent wrapper.

        Args:
            session_id: Optional session ID for tracing.
            user_id: Optional user ID for tracing.
        """
        self.session_id = session_id or f"session-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        self.user_id = user_id
        self.agent = None
        self.state: AgentState = {
            "messages": [],
            "pii_detected": False,
            "pii_summary": None,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "uploaded_files": []
        }

    async def initialize(self):
        """Initialize the agent (load tools, compile graph)."""
        self.agent = await create_agent(
            session_id=self.session_id,
            user_id=self.user_id
        )
        logger.info(f"Agent initialized with session {self.session_id}")

    async def chat(
        self,
        message: str,
        files: list[str] | None = None
    ) -> dict[str, Any]:
        """
        Send a message to the agent and get a response.

        Args:
            message: User message.
            files: Optional list of file paths being referenced.

        Returns:
            Dictionary with response and metadata.
        """
        if self.agent is None:
            await self.initialize()

        # Track uploaded files
        if files:
            self.state["uploaded_files"].extend(files)

        # Add user message
        self.state["messages"].append(HumanMessage(content=message))

        # Invoke the agent with a recursion limit to prevent infinite tool loops.
        # 15 steps ≈ 6 tool rounds. At ~55s per LLM call, that's ~330s total.
        try:
            result = await self.agent.ainvoke(
                self.state,
                config={"recursion_limit": 15}
            )
        except GraphRecursionError:
            logger.warning(f"Agent hit recursion limit for session {self.session_id}")
            # Return whatever partial results we have
            result = self.state
            result["messages"].append(AIMessage(
                content="I've completed several analysis steps but reached the processing limit. "
                "Here's what I found so far based on the tools I used. "
                "You can ask a follow-up question to continue the analysis."
            ))

        # Update state
        self.state = result

        # Extract the response
        response_message = result["messages"][-1]
        response_content = (
            response_message.content
            if hasattr(response_message, "content")
            else str(response_message)
        )

        return {
            "response": response_content,
            "pii_detected": result.get("pii_detected", False),
            "pii_summary": result.get("pii_summary"),
            "session_id": self.session_id
        }

    async def reset(self):
        """Reset the conversation state."""
        self.state = {
            "messages": [],
            "pii_detected": False,
            "pii_summary": None,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "uploaded_files": []
        }
        logger.info(f"Agent state reset for session {self.session_id}")

    def get_conversation_history(self) -> list[dict[str, str]]:
        """Get the conversation history."""
        history = []
        for msg in self.state["messages"]:
            if isinstance(msg, HumanMessage):
                history.append({"role": "user", "content": msg.content})
            elif isinstance(msg, AIMessage):
                history.append({"role": "assistant", "content": msg.content})
            elif isinstance(msg, SystemMessage):
                history.append({"role": "system", "content": msg.content})
        return history
