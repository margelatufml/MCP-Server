# Data Scientist Helper Agent

> **Production-grade multi-agent AI system** for conversational data analysis — 3 specialized MCP servers, 29 tools, LangGraph orchestration, and full LLM observability.

![Architecture](https://img.shields.io/badge/Architecture-Microservices-blue)
![LLM](https://img.shields.io/badge/LLM-OpenAI%20GPT--4-green)
![Framework](https://img.shields.io/badge/Framework-LangGraph-purple)
![MCP](https://img.shields.io/badge/Protocol-MCP-orange)
![Docker](https://img.shields.io/badge/Deploy-Docker%20Compose-2496ED)
![Observability](https://img.shields.io/badge/Observability-Langfuse-yellow)

## Overview

An AI-powered data science assistant that lets users upload CSV files, ask questions in natural language, and receive analysis, visualizations, and trained ML models — all through a chat interface. Built with a **microservices architecture** using the **Model Context Protocol (MCP)** for tool orchestration and **LangGraph** for agentic reasoning.

**Key metrics:**
- **10 containerized services** orchestrated via Docker Compose
- **3 MCP servers** with **29 tools** for visualization, code execution, and ML pipelines
- **End-to-end LLM observability** via Langfuse (traces, costs, latencies)
- **PII compliance** via Microsoft Presidio + spaCy NER

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Vega-Embed |
| **Agent** | Python, FastAPI, LangGraph, OpenAI GPT-4 |
| **MCP Servers** | Python, FastMCP, Vega-Lite, Pandas, Scikit-learn |
| **Observability** | Langfuse, PostgreSQL |
| **Security** | Microsoft Presidio, spaCy NER |
| **Infrastructure** | Docker Compose, Nginx, WebSocket |

## Features

- **Modern React UI** with dark theme, chat interface, and session management
- **Vega-Embed Visualizations** - Charts render directly in the chat
- **Langfuse Integration** - Full observability of all LLM calls and tool usage
- **PII Protection** - Microsoft Presidio-based detection and redaction
- **Three MCP Servers**:
  - **Vega-Lite** - Create beautiful data visualizations
  - **Python Executor** - Sandboxed Python code execution
  - **Pipeline Designer** - ETL operations and ML model training
- **Conversation Memory** - Multi-turn conversations with context
- **CSV Analysis** - Upload and analyze data files directly

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Docker Compose                            │
├─────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐                                               │
│  │   Frontend   │──────────┐                                    │
│  │   (React)    │          │                                    │
│  │   :3000      │          ▼                                    │
│  └──────────────┘   ┌─────────────────────────────────────┐    │
│                     │          Agent Service               │    │
│                     │  ┌─────────┐  ┌─────────┐  ┌──────┐ │    │
│                     │  │LangGraph│  │Langfuse │  │ PII  │ │    │
│                     │  │ Agent   │──│Callback │──│Guard │ │    │
│                     │  └─────────┘  └─────────┘  └──────┘ │    │
│                     │       │         :8000                │    │
│                     └───────┼──────────────────────────────┘    │
│                             │ MCP Client                        │
│    ┌────────────────────────┼────────────────────────┐         │
│    ▼                        ▼                        ▼         │
│  ┌──────────────┐    ┌──────────────┐    ┌───────────────────┐ │
│  │  MCP Server  │    │  MCP Server  │    │    MCP Server     │ │
│  │  Vega-Lite   │    │   Python     │    │     Pipeline      │ │
│  │    :8001     │    │    :8002     │    │      :8003        │ │
│  └──────────────┘    └──────────────┘    └───────────────────┘ │
│                                                                 │
│  ┌──────────────┐    ┌──────────────┐                          │
│  │   Langfuse   │────│  PostgreSQL  │                          │
│  │    :3001     │    │  (internal)  │                          │
│  └──────────────┘    └──────────────┘                          │
└─────────────────────────────────────────────────────────────────┘
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- OpenAI API key

### 1. Clone and Configure

```bash
cd /path/to/project
cp .env.example .env
```

Edit `.env` and add your OpenAI API key:
```env
OPENAI_API_KEY=sk-your-actual-api-key
```

### 2. Start Everything

```bash
./start.sh
```

Or manually:
```bash
docker compose up --build -d
```

### 3. Access the Application

| Service | URL | Description |
|---------|-----|-------------|
| **Frontend** | http://localhost:3000 | Main chat interface |
| **API** | http://localhost:8000 | REST API & WebSocket |
| **Langfuse** | http://localhost:3001 | LLM observability dashboard |

## Setting Up Langfuse

1. Go to http://localhost:3001
2. Create a new account
3. Create a new project
4. Go to Settings → API Keys → Create new key
5. Copy the keys to your `.env` file:
   ```env
   LANGFUSE_SECRET_KEY=sk-lf-...
   LANGFUSE_PUBLIC_KEY=pk-lf-...
   ```
6. Restart the agent: `docker compose restart agent`

## Usage Examples

### Analyze a CSV File

1. Click the 📎 button to attach a CSV file
2. Type: "Analyze this dataset and show me key statistics"
3. The agent will load, analyze, and visualize your data

### Create Visualizations

Ask the agent:
- "Create a bar chart showing sales by region"
- "Make a scatter plot of age vs salary"
- "Show me a histogram of the price distribution"

Charts render directly in the chat using Vega-Lite!

### Train ML Models

```
Train a random forest model to predict salary using
age, department, and years_experience as features.
Then evaluate the model and show feature importance.
```

### Execute Python Code

```
Use Python to calculate the correlation matrix
for all numeric columns and identify the strongest
correlations.
```

## API Reference

### Chat
```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello!", "session_id": "my-session"}'
```

### Analyze File
```bash
curl -X POST http://localhost:8000/analyze \
  -F "file=@data.csv" \
  -F "prompt=Analyze this data"
```

### Check PII
```bash
curl -X POST http://localhost:8000/check-pii \
  -H "Content-Type: application/json" \
  -d '{"text": "Contact john@example.com"}'
```

### WebSocket Chat
Connect to `ws://localhost:8000/ws/{session_id}` for real-time chat.

## MCP Server Tools

### Vega-Lite Server
| Tool | Description |
|------|-------------|
| `save_data` | Store data for visualization |
| `create_chart` | Create chart with simple interface |
| `visualize_data` | Create chart with full Vega-Lite spec |
| `list_datasets` | List stored datasets |

### Python Executor
| Tool | Description |
|------|-------------|
| `execute_python` | Run Python code with data science libs |
| `load_csv_to_namespace` | Load CSV into execution namespace |
| `get_variable` | Get variable from namespace |
| `list_variables` | List all variables |

### Pipeline Designer
| Tool | Description |
|------|-------------|
| `load_csv` | Load CSV into DataFrame |
| `describe_data` | Get statistical summary |
| `filter_data` | Filter rows by condition |
| `aggregate_data` | Group and aggregate |
| `train_model` | Train ML model |
| `predict` | Make predictions |
| `evaluate_model` | Evaluate model performance |

## Project Structure

```
├── frontend/              # React application
│   ├── src/
│   │   ├── components/   # React components
│   │   ├── hooks/        # Custom hooks
│   │   ├── services/     # API services
│   │   └── types/        # TypeScript types
│   ├── Dockerfile
│   └── nginx.conf
│
├── agent/                 # Python agent service
│   ├── app/
│   │   ├── main.py       # FastAPI application
│   │   ├── agent.py      # LangGraph agent
│   │   ├── pii_handler.py # Presidio PII
│   │   └── mcp_client.py # MCP connections
│   └── Dockerfile
│
├── mcp-vegalite/         # Vega-Lite MCP server
├── mcp-python-executor/  # Python executor MCP
├── mcp-pipeline/         # Pipeline MCP server
│
├── docker-compose.yml    # Service orchestration
├── start.sh             # Startup script
└── .env.example         # Environment template
```

## Development

### Run Without Docker

```bash
# Install frontend dependencies
cd frontend && npm install && npm run dev

# Install agent dependencies
cd agent && pip install -r requirements.txt
python -m spacy download en_core_web_sm
uvicorn app.main:app --reload

# Run MCP servers
python mcp-vegalite/server.py
python mcp-python-executor/server.py
python mcp-pipeline/server.py
```

### Run Tests

```bash
# Unit tests
cd agent && pytest tests/ -v

# Integration tests (with Docker running)
pytest tests/test_integration.py -v
```

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | OpenAI API key | Required |
| `OPENAI_MODEL` | Model to use | `gpt-4` |
| `LANGFUSE_SECRET_KEY` | Langfuse secret | Optional |
| `LANGFUSE_PUBLIC_KEY` | Langfuse public key | Optional |
| `LANGFUSE_HOST` | Langfuse URL | `http://langfuse:3000` |

## Troubleshooting

### Services won't start
```bash
docker compose logs -f          # View all logs
docker compose logs agent       # View agent logs
docker compose restart agent    # Restart agent
```

### Langfuse not connecting
1. Ensure Langfuse is healthy: `docker compose ps`
2. Create API keys in Langfuse UI
3. Update `.env` with keys
4. Restart: `docker compose restart agent`

### MCP tools not available
```bash
docker compose logs mcp-vegalite
docker compose logs mcp-python-executor
docker compose logs mcp-pipeline
```

## Security

- **PII Protection**: All user messages are scanned and PII is redacted before processing
- **Sandboxed Execution**: Python code runs in an isolated environment
- **No Persistent Storage**: Conversation data is stored in browser localStorage only

## License

MIT License
