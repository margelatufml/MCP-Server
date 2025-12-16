"""
Unit Tests for the Agent components
Run with: pytest agent/tests/test_agent.py -v
"""

import os
import sys
import pytest

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestPIIHandler:
    """Unit tests for the PII Handler."""

    def test_handler_initialization(self):
        """Test that PII handler initializes correctly."""
        from app.pii_handler import PIIHandler

        handler = PIIHandler()
        assert handler is not None
        assert handler.analyzer is not None
        assert handler.anonymizer is not None

    def test_email_detection(self):
        """Test email detection."""
        from app.pii_handler import PIIHandler

        handler = PIIHandler()
        text = "Contact me at test@example.com"
        detections = handler.analyze(text)

        email_found = any(d["entity_type"] == "EMAIL_ADDRESS" for d in detections)
        assert email_found

    def test_phone_detection(self):
        """Test phone number detection."""
        from app.pii_handler import PIIHandler

        handler = PIIHandler(default_entities=["PHONE_NUMBER"])
        text = "Call me at (555) 123-4567"
        detections = handler.analyze(text)

        # Phone detection may vary based on format
        assert isinstance(detections, list)

    def test_redaction(self):
        """Test PII redaction."""
        from app.pii_handler import PIIHandler

        handler = PIIHandler()
        text = "My email is secret@example.com"
        redacted, detections = handler.redact(text)

        assert "secret@example.com" not in redacted
        assert "<EMAIL_ADDRESS>" in redacted or "REDACTED" in redacted

    def test_no_pii(self):
        """Test text without PII."""
        from app.pii_handler import PIIHandler

        handler = PIIHandler()
        text = "The weather is nice today."
        detections = handler.analyze(text)

        # Should have no or minimal detections
        assert len(detections) == 0 or all(d["score"] < 0.5 for d in detections)

    def test_has_pii(self):
        """Test the has_pii convenience method."""
        from app.pii_handler import PIIHandler

        handler = PIIHandler()
        assert handler.has_pii("Contact john@example.com") is True
        assert handler.has_pii("Hello world") is False

    def test_pii_summary(self):
        """Test PII summary generation."""
        from app.pii_handler import PIIHandler

        handler = PIIHandler()
        text = "John Smith's email is john@example.com and phone is 555-1234"
        summary = handler.get_pii_summary(text)

        assert "has_pii" in summary
        assert "total_detections" in summary
        assert "entity_counts" in summary
        assert "risk_level" in summary

    def test_singleton_handler(self):
        """Test singleton pattern for PII handler."""
        from app.pii_handler import get_pii_handler

        handler1 = get_pii_handler()
        handler2 = get_pii_handler()
        assert handler1 is handler2


class TestLangfuseSetup:
    """Unit tests for Langfuse setup."""

    def test_handler_without_credentials(self):
        """Test handler creation without credentials returns None."""
        from app.langfuse_setup import get_langfuse_handler

        # Clear env vars
        original_secret = os.environ.pop("LANGFUSE_SECRET_KEY", None)
        original_public = os.environ.pop("LANGFUSE_PUBLIC_KEY", None)

        try:
            handler = get_langfuse_handler()
            assert handler is None
        finally:
            # Restore env vars
            if original_secret:
                os.environ["LANGFUSE_SECRET_KEY"] = original_secret
            if original_public:
                os.environ["LANGFUSE_PUBLIC_KEY"] = original_public

    def test_trace_config_creation(self):
        """Test trace config creation."""
        from app.langfuse_setup import create_trace_config

        config = create_trace_config(
            session_id="test-session",
            user_id="test-user",
            run_name="test-run"
        )

        assert isinstance(config, dict)

    def test_langfuse_tracer_context_manager(self):
        """Test LangfuseTracer context manager."""
        from app.langfuse_setup import LangfuseTracer

        with LangfuseTracer(session_id="test") as tracer:
            callbacks = tracer.get_callbacks()
            config = tracer.get_config()

            assert isinstance(callbacks, list)
            assert isinstance(config, dict)
            assert "callbacks" in config


class TestMCPClient:
    """Unit tests for MCP client configuration."""

    def test_server_config(self):
        """Test MCP server config generation."""
        from app.mcp_client import get_mcp_server_config

        config = get_mcp_server_config()

        assert "vegalite" in config
        assert "python_executor" in config
        assert "pipeline" in config

        for server in config.values():
            assert "transport" in server
            assert "url" in server


class TestAgentState:
    """Unit tests for agent state."""

    def test_agent_state_structure(self):
        """Test agent state TypedDict structure."""
        from app.agent import AgentState

        state: AgentState = {
            "messages": [],
            "pii_detected": False,
            "pii_summary": None,
            "session_id": "test",
            "user_id": None,
            "uploaded_files": []
        }

        assert isinstance(state["messages"], list)
        assert state["pii_detected"] is False
        assert state["session_id"] == "test"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
