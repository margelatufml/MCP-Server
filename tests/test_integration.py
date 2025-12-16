"""
Integration Tests for the Data Scientist Helper Agent
Run with: pytest tests/test_integration.py -v
"""

import os
import sys
import pytest
import asyncio
import httpx

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Base URL for the API
BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")

# Test data
SAMPLE_CSV_PATH = os.path.join(os.path.dirname(__file__), "sample_data.csv")


class TestHealthEndpoint:
    """Tests for the health check endpoint."""

    @pytest.mark.asyncio
    async def test_health_check(self):
        """Test that the health endpoint returns OK."""
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{BASE_URL}/health")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "healthy"
            assert "services" in data


class TestPIIDetection:
    """Tests for PII detection functionality."""

    @pytest.mark.asyncio
    async def test_pii_detection_with_email(self):
        """Test that emails are detected as PII."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/check-pii",
                json={"text": "Contact me at john.doe@example.com"}
            )
            assert response.status_code == 200
            data = response.json()
            assert data["has_pii"] is True
            assert "EMAIL_ADDRESS" in data["summary"]["entity_counts"]

    @pytest.mark.asyncio
    async def test_pii_detection_with_phone(self):
        """Test that phone numbers are detected as PII."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/check-pii",
                json={"text": "Call me at 555-123-4567"}
            )
            assert response.status_code == 200
            data = response.json()
            assert data["has_pii"] is True

    @pytest.mark.asyncio
    async def test_pii_detection_without_pii(self):
        """Test that clean text is not flagged."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/check-pii",
                json={"text": "The weather is nice today."}
            )
            assert response.status_code == 200
            data = response.json()
            assert data["has_pii"] is False

    @pytest.mark.asyncio
    async def test_pii_redaction(self):
        """Test that PII is properly redacted."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/check-pii",
                json={"text": "Contact John Smith at john@example.com"}
            )
            assert response.status_code == 200
            data = response.json()
            # Check that original email is not in redacted text
            assert "john@example.com" not in data["redacted_text"]


class TestChatEndpoint:
    """Tests for the chat endpoint."""

    @pytest.mark.asyncio
    async def test_simple_chat(self):
        """Test basic chat functionality."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{BASE_URL}/chat",
                json={"message": "Hello, what can you help me with?"}
            )
            assert response.status_code == 200
            data = response.json()
            assert "response" in data
            assert "session_id" in data
            assert len(data["response"]) > 0

    @pytest.mark.asyncio
    async def test_chat_session_persistence(self):
        """Test that chat sessions persist."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            # First message
            response1 = await client.post(
                f"{BASE_URL}/chat",
                json={"message": "My name is Alice."}
            )
            assert response1.status_code == 200
            session_id = response1.json()["session_id"]

            # Second message with same session
            response2 = await client.post(
                f"{BASE_URL}/chat",
                json={
                    "message": "What's my name?",
                    "session_id": session_id
                }
            )
            assert response2.status_code == 200
            # The agent should remember the name from context


class TestFileAnalysis:
    """Tests for file analysis endpoint."""

    @pytest.mark.asyncio
    async def test_csv_upload(self):
        """Test CSV file upload and analysis."""
        if not os.path.exists(SAMPLE_CSV_PATH):
            pytest.skip("Sample CSV not found")

        async with httpx.AsyncClient(timeout=120.0) as client:
            with open(SAMPLE_CSV_PATH, "rb") as f:
                response = await client.post(
                    f"{BASE_URL}/analyze",
                    files={"file": ("sample_data.csv", f, "text/csv")},
                    data={"prompt": "Describe the dataset. How many rows and columns does it have?"}
                )
            assert response.status_code == 200
            data = response.json()
            assert "response" in data


class TestSessionManagement:
    """Tests for session management."""

    @pytest.mark.asyncio
    async def test_session_history(self):
        """Test getting session history."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Create a session
            response = await client.post(
                f"{BASE_URL}/chat",
                json={"message": "Hello"}
            )
            session_id = response.json()["session_id"]

            # Get history
            history_response = await client.get(
                f"{BASE_URL}/session/{session_id}/history"
            )
            assert history_response.status_code == 200
            data = history_response.json()
            assert "history" in data

    @pytest.mark.asyncio
    async def test_session_reset(self):
        """Test resetting a session."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Create a session
            response = await client.post(
                f"{BASE_URL}/chat",
                json={"message": "Hello"}
            )
            session_id = response.json()["session_id"]

            # Reset
            reset_response = await client.post(
                f"{BASE_URL}/session/{session_id}/reset"
            )
            assert reset_response.status_code == 200

    @pytest.mark.asyncio
    async def test_session_delete(self):
        """Test deleting a session."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Create a session
            response = await client.post(
                f"{BASE_URL}/chat",
                json={"message": "Hello"}
            )
            session_id = response.json()["session_id"]

            # Delete
            delete_response = await client.delete(
                f"{BASE_URL}/session/{session_id}"
            )
            assert delete_response.status_code == 200

            # Verify it's gone
            history_response = await client.get(
                f"{BASE_URL}/session/{session_id}/history"
            )
            assert history_response.status_code == 404


class TestMCPTools:
    """Tests that verify MCP tools are working."""

    @pytest.mark.asyncio
    async def test_data_analysis_request(self):
        """Test that the agent can process data analysis requests."""
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{BASE_URL}/chat",
                json={
                    "message": "Can you load a CSV file and describe its contents? The file should be at /data/sample_data.csv"
                }
            )
            assert response.status_code == 200
            data = response.json()
            assert "response" in data


# Unit tests for PII Handler (can run without Docker)
class TestPIIHandlerUnit:
    """Unit tests for the PII Handler class."""

    def test_import_pii_handler(self):
        """Test that PII handler can be imported."""
        try:
            from agent.app.pii_handler import PIIHandler
            handler = PIIHandler()
            assert handler is not None
        except ImportError:
            pytest.skip("PII handler not available (run from project root)")

    def test_pii_detection_local(self):
        """Test PII detection locally."""
        try:
            from agent.app.pii_handler import PIIHandler

            handler = PIIHandler()
            text = "Contact John at john@example.com or call 555-1234"
            detections = handler.analyze(text)
            assert len(detections) > 0
        except ImportError:
            pytest.skip("PII handler not available")

    def test_pii_redaction_local(self):
        """Test PII redaction locally."""
        try:
            from agent.app.pii_handler import PIIHandler

            handler = PIIHandler()
            text = "My email is test@example.com"
            redacted, detections = handler.redact(text)
            assert "test@example.com" not in redacted
            assert len(detections) > 0
        except ImportError:
            pytest.skip("PII handler not available")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
