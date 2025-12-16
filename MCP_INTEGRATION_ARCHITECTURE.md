# MCP Integration Architecture

## Overview

This document explains how the Data Scientist Helper Agent integrates with MCP (Model Context Protocol) servers and how it automatically decides which tools to call based on user requests.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              USER REQUEST                                    │
│                    "Create a bar chart from sales.csv"                       │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           FastAPI Endpoint                                   │
│                         POST /chat or /analyze                               │
│                              (main.py)                                       │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DataScientistAgent                                    │
│                            (agent.py)                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                      LangGraph Workflow                              │    │
│  │  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐          │    │
│  │  │ PII Redaction│───▶│    Agent     │───▶│    Tools     │          │    │
│  │  │    Node      │    │    Node      │    │    Node      │          │    │
│  │  └──────────────┘    └──────────────┘    └──────────────┘          │    │
│  │         │                   │                   │                   │    │
│  │         │                   │                   │                   │    │
│  │         │          ┌───────▼────────┐          │                   │    │
│  │         │          │   GPT-4o LLM   │          │                   │    │
│  │         │          │ (with tools    │          │                   │    │
│  │         │          │   bound)       │          │                   │    │
│  │         │          └───────┬────────┘          │                   │    │
│  │         │                  │                   │                   │    │
│  │         │                  │ Tool Call         │                   │    │
│  │         │                  │ Decision          │                   │    │
│  │         │                  ▼                   ▼                   │    │
│  │         │          ┌───────────────────────────────┐               │    │
│  │         │          │      MCP Tools (Traced)       │               │    │
│  │         │          │     (traced_tools.py)         │               │    │
│  │         │          └───────────────────────────────┘               │    │
│  └─────────│──────────────────────────────────────────────────────────┘    │
└────────────│────────────────────────────────────────────────────────────────┘
             │
             ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          MCP Client Layer                                    │
│                         (mcp_client.py)                                      │
│                   langchain-mcp-adapters Library                             │
└─────────────────────────────────────────────────────────────────────────────┘
             │
             ├──────────────────────┬──────────────────────┐
             ▼                      ▼                      ▼
┌────────────────────┐  ┌────────────────────┐  ┌────────────────────┐
│  MCP Vega-Lite     │  │  MCP Python        │  │  MCP Pipeline      │
│  Server            │  │  Executor          │  │  Designer          │
│  (port 8001)       │  │  (port 8002)       │  │  (port 8003)       │
│                    │  │                    │  │                    │
│  Tools:            │  │  Tools:            │  │  Tools:            │
│  - save_data       │  │  - execute_python  │  │  - load_csv        │
│  - list_datasets   │  │  - load_csv_to_ns  │  │  - describe_data   │
│  - get_dataset     │  │  - get_variable    │  │  - filter_data     │
│  - visualize_data  │  │  - list_variables  │  │  - transform_col   │
│  - create_chart    │  │  - clear_namespace │  │  - aggregate_data  │
│  - delete_dataset  │  │                    │  │  - train_model     │
│  - load_csv_chart  │  │                    │  │  - predict         │
└────────────────────┘  └────────────────────┘  └────────────────────┘
```

---

## File Structure

```
/agent/app/
├── main.py              # FastAPI application, API endpoints
├── agent.py             # LangGraph agent definition, tool binding
├── mcp_client.py        # MCP server connections via SSE
├── traced_tools.py      # Langfuse tracing wrapper for MCP tools
├── langfuse_setup.py    # Langfuse callback handlers
└── pii_handler.py       # PII detection and redaction
```

---

## How Tool Calling Works

### Step 1: MCP Client Initialization
**File: `mcp_client.py`**

```python
def get_mcp_server_config() -> dict[str, dict[str, Any]]:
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
```

The `MultiServerMCPClient` from `langchain-mcp-adapters` connects to all three MCP servers via Server-Sent Events (SSE).

### Step 2: Tool Discovery
**File: `agent.py` → `create_agent()` function**

```python
async def create_agent(session_id, user_id, mcp_client):
    # Get MCP tools from all servers
    if mcp_client:
        tools = await mcp_client.get_tools()
    else:
        mcp_manager = MCPToolManager()
        await mcp_manager.connect()
        tools = await mcp_manager.get_tools()

    # Wrap tools with Langfuse tracing
    tools = wrap_tools_with_tracing(tools, session_id=session_id)
```

At startup, the agent:
1. Connects to all MCP servers
2. Fetches available tools from each server
3. Wraps tools with Langfuse tracing for observability

### Step 3: Tool Binding to LLM
**File: `agent.py`**

```python
# Initialize the LLM
llm = ChatOpenAI(
    model=os.getenv("OPENAI_MODEL", "gpt-4o"),
    temperature=0.1,
)

# Bind tools to the LLM - THIS IS WHERE THE MAGIC HAPPENS
if tools:
    llm_with_tools = llm.bind_tools(tools)
```

The `bind_tools()` method:
- Converts MCP tools to OpenAI function calling format
- Provides tool schemas to the LLM
- Enables the LLM to output structured tool calls

### Step 4: The Decision Process (LLM Decides)

The LLM (GPT-4o) receives:
1. **System Prompt** with capabilities description
2. **User Message** with the request
3. **Tool Schemas** describing all available tools

**System Prompt (agent.py):**
```python
SYSTEM_PROMPT = """You are a Data Scientist Helper Agent with access to powerful data analysis tools.

Your capabilities include:
1. **Data Visualization** (via Vega-Lite MCP Server):
   - Create charts using Vega-Lite specifications
   - Use `load_csv_for_chart` to load a CSV file
   - Then use `create_chart` or `visualize_data`

2. **Python Code Execution** (via Python Executor MCP Server):
   - Execute Python code with pandas, numpy, scikit-learn
   - Use `execute_python` for computations

3. **Data Pipeline Operations** (via Pipeline Designer MCP Server):
   - Use `load_csv` to load CSV files
   - ETL: `filter_data`, `transform_column`, `aggregate_data`
   - ML: `train_model`, `predict`, `evaluate_model`
...
"""
```

The LLM analyzes the user's request and decides:
- **Which tool(s) to call** based on the task
- **What arguments to pass** to each tool
- **In what order** to execute them

### Step 5: LangGraph Workflow Execution
**File: `agent.py`**

```python
# Build the graph
graph_builder = StateGraph(AgentState)

# Add nodes
graph_builder.add_node("pii_redaction", pii_redaction_node)
graph_builder.add_node("agent", agent_node)
graph_builder.add_node("tools", ToolNode(tools))

# Add edges
graph_builder.add_edge(START, "pii_redaction")
graph_builder.add_edge("pii_redaction", "agent")

# Conditional edge: agent decides to call tools or end
graph_builder.add_conditional_edges(
    "agent",
    tools_condition,  # LangGraph's built-in tool detection
    {
        "tools": "tools",   # If tool call → execute tools
        END: END            # If no tool call → finish
    }
)
# After tools, go back to agent for more decisions
graph_builder.add_edge("tools", "agent")
```

**Workflow:**
```
START → pii_redaction → agent → [tools_condition]
                                      │
                          ┌───────────┴───────────┐
                          ▼                       ▼
                        tools                    END
                          │
                          └────────→ agent (loop back)
```

### Step 6: Tool Execution with Tracing
**File: `traced_tools.py`**

When a tool is called:

```python
def traced_async_func(*args, **kwargs):
    if langfuse:
        # Create a trace for this MCP tool call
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

        # Create a span under this trace
        span = trace.span(
            name=f"{server_name}/{tool_name}",
            input=input_data,
        )

    # Execute the actual MCP tool
    result = await original_afunc(*args, **kwargs)

    # Record output
    span.end(output=str(result)[:2000])
    trace.update(output=str(result)[:1000])
```

---

## Example Flow: "Create a bar chart from sales.csv"

### 1. User sends request:
```json
POST /chat
{
  "message": "Create a bar chart showing total sales by region from /data/sales.csv",
  "session_id": "abc123"
}
```

### 2. Agent receives message and LLM decides:

The LLM analyzes the request and generates tool calls:

```json
{
  "tool_calls": [
    {
      "name": "load_csv_for_chart",
      "arguments": {
        "file_path": "/data/sales.csv",
        "dataset_name": "sales_data"
      }
    }
  ]
}
```

### 3. First tool executes (mcp-vegalite):
```
→ MCP Vega-Lite Server receives: load_csv_for_chart
→ Reads CSV, stores data
→ Returns: {"success": true, "dataset": "sales_data", "columns": ["region", "sales"]}
```

### 4. LLM receives result and decides next step:

```json
{
  "tool_calls": [
    {
      "name": "create_chart",
      "arguments": {
        "dataset_name": "sales_data",
        "chart_type": "bar",
        "x_field": "region",
        "y_field": "sales",
        "title": "Total Sales by Region"
      }
    }
  ]
}
```

### 5. Second tool executes (mcp-vegalite):
```
→ MCP Vega-Lite Server receives: create_chart
→ Generates Vega-Lite specification
→ Returns: {"success": true, "spec": {...vega-lite JSON...}}
```

### 6. LLM generates final response:

The agent returns the chart specification to the user with explanation.

---

## Langfuse Observability

### What You See in Langfuse (http://localhost:3001)

For the above example, you'll see:

| Trace Name | Tags | Input | Output |
|------------|------|-------|--------|
| MCP Tool: load_csv_for_chart | mcp-vegalite, mcp-tool | {"file_path": "/data/sales.csv"} | {"success": true, "dataset": "sales_data"} |
| MCP Tool: create_chart | mcp-vegalite, mcp-tool | {"dataset_name": "sales_data", "chart_type": "bar"} | {"success": true, "spec": {...}} |

### Trace Hierarchy:
```
Session: abc123
├── LLM Generation (ChatOpenAI)
│   └── Tool Decision: load_csv_for_chart
├── MCP Tool: load_csv_for_chart
│   └── mcp-vegalite/load_csv_for_chart (span)
├── LLM Generation (ChatOpenAI)
│   └── Tool Decision: create_chart
└── MCP Tool: create_chart
    └── mcp-vegalite/create_chart (span)
```

---

## Tool-to-Server Mapping

**File: `traced_tools.py`**

```python
TOOL_SERVER_MAPPING = {
    # Vega-Lite MCP Server tools
    "save_data": "mcp-vegalite",
    "list_datasets": "mcp-vegalite",
    "visualize_data": "mcp-vegalite",
    "create_chart": "mcp-vegalite",
    "load_csv_for_chart": "mcp-vegalite",

    # Python Executor MCP Server tools
    "execute_python": "mcp-python-executor",
    "load_csv_to_namespace": "mcp-python-executor",
    "get_variable": "mcp-python-executor",

    # Pipeline Designer MCP Server tools
    "load_csv": "mcp-pipeline",
    "describe_data": "mcp-pipeline",
    "filter_data": "mcp-pipeline",
    "train_model": "mcp-pipeline",
    "predict": "mcp-pipeline",
}
```

---

## Environment Configuration

```env
# MCP Server URLs (Docker internal network)
MCP_VEGALITE_URL=http://mcp-vegalite:8001/sse
MCP_PYTHON_EXECUTOR_URL=http://mcp-python-executor:8002/sse
MCP_PIPELINE_URL=http://mcp-pipeline:8003/sse

# LLM Configuration
OPENAI_API_KEY=sk-proj-...
OPENAI_MODEL=gpt-4o

# Langfuse Configuration
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_HOST=http://langfuse:3000
```

---

## Key Decision Points

### 1. How does the LLM decide which tool to use?

The LLM uses:
- **Tool descriptions** from MCP server schemas
- **System prompt** guidance on when to use each tool
- **User intent** analysis from the message
- **Context** from previous messages in the conversation

### 2. When does the agent stop calling tools?

The agent stops when:
- The LLM generates a response WITHOUT tool calls
- The `tools_condition` in LangGraph returns `END`
- An error occurs and the agent reports it

### 3. How are multiple tools chained?

LangGraph's loop:
```
agent → tool → agent → tool → agent → END
```

The agent node runs after each tool execution, allowing the LLM to:
- Analyze tool results
- Decide if more tools are needed
- Generate the final response

---

## Debugging Tips

1. **Check tool availability:**
   ```bash
   curl http://localhost:8000/health
   ```

2. **View Langfuse traces:**
   - Go to http://localhost:3001
   - Filter by session_id or tags

3. **Check agent logs:**
   ```bash
   docker logs data-scientist-agent -f
   ```

4. **Test individual MCP servers:**
   ```bash
   # Vega-Lite
   curl http://localhost:8001/health

   # Python Executor
   curl http://localhost:8002/health

   # Pipeline
   curl http://localhost:8003/health
   ```
