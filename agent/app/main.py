"""
FastAPI Application
Main entry point for the Data Scientist Helper Agent API.
"""

import os
import logging
import uuid
import shutil
from typing import Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv

from app.agent import DataScientistAgent
from app.pii_handler import get_pii_handler, PIIHandler

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Data directory for uploaded files
DATA_DIR = os.getenv("DATA_DIR", "/data")
os.makedirs(DATA_DIR, exist_ok=True)

# Session storage for agents
_sessions: dict[str, DataScientistAgent] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    logger.info("Starting Data Scientist Helper Agent API")

    # Initialize PII handler at startup
    try:
        pii_handler = get_pii_handler()
        logger.info("PII Handler initialized")
    except Exception as e:
        logger.error(f"Failed to initialize PII handler: {e}")

    yield

    # Cleanup on shutdown
    logger.info("Shutting down Data Scientist Helper Agent API")
    _sessions.clear()


# Create FastAPI app
app = FastAPI(
    title="Data Scientist Helper Agent",
    description="A multi-purpose AI agent for data analysis with MCP servers",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request/Response Models
class ChatRequest(BaseModel):
    """Chat request model."""
    message: str
    session_id: str | None = None
    user_id: str | None = None


class ChatResponse(BaseModel):
    """Chat response model."""
    response: str
    session_id: str
    pii_detected: bool = False
    pii_summary: dict[str, Any] | None = None


class PIICheckRequest(BaseModel):
    """PII check request model."""
    text: str


class PIICheckResponse(BaseModel):
    """PII check response model."""
    has_pii: bool
    summary: dict[str, Any]
    redacted_text: str


class HealthResponse(BaseModel):
    """Health check response model."""
    status: str
    version: str
    services: dict[str, str]


# Helper functions
def get_or_create_session(session_id: str | None, user_id: str | None = None) -> DataScientistAgent:
    """Get existing session or create a new one."""
    if session_id and session_id in _sessions:
        return _sessions[session_id]

    # Create new session
    new_session_id = session_id or str(uuid.uuid4())
    agent = DataScientistAgent(session_id=new_session_id, user_id=user_id)
    _sessions[new_session_id] = agent
    logger.info(f"Created new session: {new_session_id}")
    return agent


async def save_uploaded_file(file: UploadFile) -> str:
    """Save uploaded file and return the path. Converts xlsx/xls to csv automatically."""
    file_ext = os.path.splitext(file.filename)[1].lower() if file.filename else ""
    unique_id = str(uuid.uuid4())

    if file_ext in (".xlsx", ".xls"):
        # Save the Excel file temporarily, then convert to CSV using openpyxl
        import csv as csv_mod
        from openpyxl import load_workbook

        tmp_path = os.path.join(DATA_DIR, f"{unique_id}{file_ext}")
        with open(tmp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        csv_path = os.path.join(DATA_DIR, f"{unique_id}.csv")
        try:
            wb = load_workbook(tmp_path, read_only=True, data_only=True)
            ws = wb.active
            row_count = 0
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv_mod.writer(f)
                for row in ws.iter_rows(values_only=True):
                    writer.writerow(row)
                    row_count += 1
            wb.close()
            logger.info(f"Converted {file.filename} ({file_ext}) to CSV: {csv_path} ({row_count} rows)")
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

        return csv_path
    else:
        # Save as-is for csv, json, parquet
        file_path = os.path.join(DATA_DIR, f"{unique_id}{file_ext}")
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        logger.info(f"Saved uploaded file: {file_path}")
        return file_path


# API Endpoints
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        services={
            "agent": "running",
            "pii_handler": "running",
            "mcp_vegalite": os.getenv("MCP_VEGALITE_URL", "not configured"),
            "mcp_python_executor": os.getenv("MCP_PYTHON_EXECUTOR_URL", "not configured"),
            "mcp_pipeline": os.getenv("MCP_PIPELINE_URL", "not configured")
        }
    )


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Send a message to the agent.

    Args:
        request: Chat request with message and optional session/user IDs.

    Returns:
        Agent's response with session info and PII detection status.
    """
    try:
        agent = get_or_create_session(request.session_id, request.user_id)
        result = await agent.chat(request.message)

        return ChatResponse(
            response=result["response"],
            session_id=result["session_id"],
            pii_detected=result.get("pii_detected", False),
            pii_summary=result.get("pii_summary")
        )

    except Exception as e:
        logger.error(f"Error in chat endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/analyze")
async def analyze_file(
    file: UploadFile = File(...),
    prompt: str = Form(...),
    session_id: str | None = Form(None),
    user_id: str | None = Form(None)
):
    """
    Upload a file and analyze it with a prompt.

    Args:
        file: CSV or data file to analyze.
        prompt: Analysis instructions.
        session_id: Optional session ID.
        user_id: Optional user ID.

    Returns:
        Agent's analysis response.
    """
    try:
        # Validate file type
        allowed_extensions = {".csv", ".json", ".parquet", ".xlsx"}
        file_ext = os.path.splitext(file.filename)[1].lower() if file.filename else ""
        if file_ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type. Allowed: {allowed_extensions}"
            )

        # Save the file
        file_path = await save_uploaded_file(file)

        # Get or create agent session
        agent = get_or_create_session(session_id, user_id)

        # Construct analysis prompt
        analysis_prompt = f"""I've uploaded a file: {file.filename}
The file is saved at: {file_path}

Please analyze it with the following instructions:
{prompt}"""

        # Send to agent
        result = await agent.chat(analysis_prompt, files=[file_path])

        return ChatResponse(
            response=result["response"],
            session_id=result["session_id"],
            pii_detected=result.get("pii_detected", False),
            pii_summary=result.get("pii_summary")
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in analyze endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/check-pii", response_model=PIICheckResponse)
async def check_pii(request: PIICheckRequest):
    """
    Check text for PII without sending to the agent.

    Args:
        request: Text to check for PII.

    Returns:
        PII detection results and redacted text.
    """
    try:
        pii_handler = get_pii_handler()
        summary = pii_handler.get_pii_summary(request.text)
        redacted_text, _ = pii_handler.redact(request.text)

        return PIICheckResponse(
            has_pii=summary["has_pii"],
            summary=summary,
            redacted_text=redacted_text
        )

    except Exception as e:
        logger.error(f"Error in check-pii endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/session/{session_id}")
async def delete_session(session_id: str):
    """
    Delete a session and its conversation history.

    Args:
        session_id: Session ID to delete.

    Returns:
        Confirmation message.
    """
    if session_id in _sessions:
        del _sessions[session_id]
        return {"message": f"Session {session_id} deleted"}
    else:
        raise HTTPException(status_code=404, detail="Session not found")


@app.get("/session/{session_id}/history")
async def get_session_history(session_id: str):
    """
    Get conversation history for a session.

    Args:
        session_id: Session ID.

    Returns:
        List of messages in the conversation.
    """
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    agent = _sessions[session_id]
    return {"session_id": session_id, "history": agent.get_conversation_history()}


@app.post("/session/{session_id}/reset")
async def reset_session(session_id: str):
    """
    Reset a session's conversation history.

    Args:
        session_id: Session ID to reset.

    Returns:
        Confirmation message.
    """
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    agent = _sessions[session_id]
    await agent.reset()
    return {"message": f"Session {session_id} reset"}


@app.websocket("/ws/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """
    WebSocket endpoint for real-time chat.

    Args:
        websocket: WebSocket connection.
        session_id: Session ID for this connection.
    """
    await websocket.accept()
    logger.info(f"WebSocket connected for session {session_id}")

    # Get or create agent
    agent = get_or_create_session(session_id)

    try:
        while True:
            # Receive message
            data = await websocket.receive_json()
            message = data.get("message", "")

            if not message:
                await websocket.send_json({"error": "Empty message"})
                continue

            # Process with agent
            try:
                result = await agent.chat(message)

                await websocket.send_json({
                    "type": "response",
                    "response": result["response"],
                    "pii_detected": result.get("pii_detected", False),
                    "pii_summary": result.get("pii_summary")
                })

            except Exception as e:
                logger.error(f"Error processing WebSocket message: {e}")
                await websocket.send_json({
                    "type": "error",
                    "error": str(e)
                })

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for session {session_id}")


# Run with uvicorn
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=os.getenv("DEBUG", "false").lower() == "true"
    )
