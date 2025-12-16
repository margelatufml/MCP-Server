"""
Langfuse Setup
Configuration for Langfuse observability and tracing.
"""

import os
import logging
from typing import Any
from functools import wraps

from langfuse.langchain import CallbackHandler as LangfuseCallbackHandler

logger = logging.getLogger(__name__)


def get_langfuse_handler(
    session_id: str | None = None,
    user_id: str | None = None,
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None
) -> LangfuseCallbackHandler | None:
    """
    Create and configure a Langfuse callback handler for LangChain.

    Args:
        session_id: Optional session ID for grouping traces.
        user_id: Optional user ID for attribution.
        tags: Optional tags for filtering traces.
        metadata: Optional metadata to attach to traces.

    Returns:
        Configured LangfuseCallbackHandler or None if not configured.

    Environment Variables Required:
        LANGFUSE_SECRET_KEY: Your Langfuse secret key
        LANGFUSE_PUBLIC_KEY: Your Langfuse public key
        LANGFUSE_HOST: Langfuse host URL (default: https://cloud.langfuse.com)
    """
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    if not secret_key or not public_key:
        logger.warning(
            "Langfuse not configured. Set LANGFUSE_SECRET_KEY and "
            "LANGFUSE_PUBLIC_KEY environment variables to enable tracing."
        )
        return None

    try:
        # Set environment variables for Langfuse SDK
        os.environ["LANGFUSE_SECRET_KEY"] = secret_key
        os.environ["LANGFUSE_PUBLIC_KEY"] = public_key
        os.environ["LANGFUSE_HOST"] = host

        # Create handler - Langfuse v3 uses simpler initialization
        # Session and user info are set via environment variables or trace context
        handler = LangfuseCallbackHandler()

        # Set trace attributes if provided
        if session_id or user_id or tags or metadata:
            # These are set on the trace context rather than handler init
            handler.trace_id = None  # Will be auto-generated
            if hasattr(handler, 'session_id'):
                handler.session_id = session_id
            if hasattr(handler, 'user_id'):
                handler.user_id = user_id
            if hasattr(handler, 'tags'):
                handler.tags = tags or ["data-scientist-agent"]
            if hasattr(handler, 'metadata'):
                handler.metadata = metadata or {}

        logger.info("Langfuse callback handler initialized successfully")
        return handler

    except Exception as e:
        logger.error(f"Failed to initialize Langfuse handler: {e}")
        return None


class LangfuseTracer:
    """
    Context manager for Langfuse tracing.

    Usage:
        with LangfuseTracer(session_id="session-123") as tracer:
            callbacks = tracer.get_callbacks()
            # Use callbacks in LangChain calls
    """

    def __init__(
        self,
        session_id: str | None = None,
        user_id: str | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None
    ):
        self.handler = get_langfuse_handler(
            session_id=session_id,
            user_id=user_id,
            tags=tags,
            metadata=metadata
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.handler:
            try:
                self.handler.flush()
            except Exception as e:
                logger.error(f"Error flushing Langfuse handler: {e}")

    def get_callbacks(self) -> list:
        """Get list of callbacks including Langfuse handler if available."""
        if self.handler:
            return [self.handler]
        return []

    def get_config(self) -> dict[str, Any]:
        """Get LangChain config dict with callbacks."""
        return {"callbacks": self.get_callbacks()}


def create_trace_config(
    session_id: str | None = None,
    user_id: str | None = None,
    run_name: str | None = None,
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None
) -> dict[str, Any]:
    """
    Create a LangChain config dictionary with Langfuse tracing.

    Args:
        session_id: Optional session ID for grouping traces.
        user_id: Optional user ID for attribution.
        run_name: Optional name for this run.
        tags: Optional tags for filtering.
        metadata: Optional metadata to attach.

    Returns:
        Config dictionary to pass to LangChain invocations.

    Usage:
        config = create_trace_config(session_id="123", user_id="user-1")
        result = chain.invoke(input, config=config)
    """
    handler = get_langfuse_handler(
        session_id=session_id,
        user_id=user_id,
        tags=tags,
        metadata=metadata
    )

    config: dict[str, Any] = {}

    if handler:
        config["callbacks"] = [handler]

    if run_name:
        config["run_name"] = run_name

    if metadata:
        config["metadata"] = metadata

    if tags:
        config["tags"] = tags

    return config


def traced(
    name: str | None = None,
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None
):
    """
    Decorator to add Langfuse tracing to a function.

    Args:
        name: Name for the trace (defaults to function name).
        tags: Tags to attach to the trace.
        metadata: Metadata to attach to the trace.

    Usage:
        @traced(name="process_query", tags=["query"])
        async def process_query(query: str):
            ...
    """
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            trace_name = name or func.__name__
            config = create_trace_config(
                run_name=trace_name,
                tags=tags,
                metadata=metadata
            )
            # Inject config if function accepts it
            if "config" in func.__code__.co_varnames:
                kwargs["config"] = config
            return await func(*args, **kwargs)

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            trace_name = name or func.__name__
            config = create_trace_config(
                run_name=trace_name,
                tags=tags,
                metadata=metadata
            )
            if "config" in func.__code__.co_varnames:
                kwargs["config"] = config
            return func(*args, **kwargs)

        if hasattr(func, '__code__') and func.__code__.co_flags & 0x80:
            return async_wrapper
        return sync_wrapper

    return decorator
