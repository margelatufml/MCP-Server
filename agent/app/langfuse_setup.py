"""
Langfuse Setup
Configuration for Langfuse observability and tracing.
Uses a custom LangChain callback handler with the direct Langfuse v2 API.
"""

import os
import logging
from typing import Any
from functools import wraps
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage
from langchain_core.outputs import LLMResult
from langfuse import Langfuse

logger = logging.getLogger(__name__)


class LangfuseCallbackHandler(BaseCallbackHandler):
    """Custom Langfuse callback handler for LangChain using the direct Langfuse v2 API.

    Uses Langfuse `generation` (not `span`) for LLM calls to enable:
    - Token usage tracking (input/output/total tokens)
    - Cost calculation (based on model name + token counts)
    - Model name display in the dashboard
    """

    def __init__(
        self,
        secret_key: str | None = None,
        public_key: str | None = None,
        host: str | None = None,
        session_id: str | None = None,
        user_id: str | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ):
        super().__init__()
        self.session_id = session_id
        self.user_id = user_id
        self.tags = tags or []
        self.metadata = metadata or {}
        self._traces: dict[str, Any] = {}
        self._generations: dict[str, Any] = {}
        self._spans: dict[str, Any] = {}
        self._model_names: dict[str, str] = {}
        self._langfuse: Langfuse | None = None

        try:
            self._langfuse = Langfuse(
                secret_key=secret_key or os.getenv("LANGFUSE_SECRET_KEY"),
                public_key=public_key or os.getenv("LANGFUSE_PUBLIC_KEY"),
                host=host or os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
            )
        except Exception as e:
            logger.error(f"Failed to init Langfuse client: {e}")

    def _extract_model_name(self, serialized: dict[str, Any], **kwargs: Any) -> str:
        """Extract model name from serialized LLM data, handling Azure OpenAI."""
        invocation_params = kwargs.get("invocation_params", {})
        if invocation_params.get("model"):
            return invocation_params["model"]
        if invocation_params.get("azure_deployment"):
            return invocation_params["azure_deployment"]

        model_kwargs = serialized.get("kwargs", {})
        name = (
            model_kwargs.get("model_name")
            or model_kwargs.get("model")
            or model_kwargs.get("azure_deployment")
            or model_kwargs.get("deployment_name")
        )
        if name:
            return name

        id_path = serialized.get("id", [])
        if id_path:
            return id_path[-1]

        return "unknown"

    def _extract_usage(self, response: LLMResult) -> dict | None:
        """Extract token usage from LLMResult for cost calculation."""
        if not response or not response.llm_output:
            return None

        token_usage = response.llm_output.get("token_usage", {})
        if not token_usage:
            token_usage = response.llm_output.get("usage", {})

        if not token_usage:
            return None

        return {
            "input": token_usage.get("prompt_tokens", 0),
            "output": token_usage.get("completion_tokens", 0),
            "total": token_usage.get("total_tokens", 0),
        }

    def _messages_to_input(self, messages: list[list[BaseMessage]]) -> list[dict]:
        """Convert LangChain messages to a serializable format for Langfuse."""
        result = []
        for batch in messages:
            for msg in batch:
                result.append({
                    "role": msg.type,
                    "content": str(msg.content)[:1000] if msg.content else "",
                })
        return result

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[BaseMessage]],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        """Called when a chat model starts. This is the primary callback for ChatOpenAI/AzureChatOpenAI."""
        if not self._langfuse:
            return
        rid = str(run_id)
        model_name = self._extract_model_name(serialized, **kwargs)
        self._model_names[rid] = model_name
        input_msgs = self._messages_to_input(messages)

        trace = self._langfuse.trace(
            name=f"LLM: {model_name}",
            session_id=self.session_id,
            user_id=self.user_id,
            input=input_msgs,
            tags=self.tags,
            metadata={**self.metadata, "model": model_name},
        )
        self._traces[rid] = trace

        # Use generation (not span) so Langfuse can track model, tokens, and cost
        self._generations[rid] = trace.generation(
            name=model_name,
            model=model_name,
            input=input_msgs,
            model_parameters={
                "temperature": serialized.get("kwargs", {}).get("temperature", 0.1),
            },
        )

    def on_llm_start(
        self,
        serialized: dict[str, Any],
        prompts: list[str],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        """Fallback for non-chat LLMs (completion models)."""
        if not self._langfuse:
            return
        rid = str(run_id)
        model_name = self._extract_model_name(serialized, **kwargs)
        self._model_names[rid] = model_name

        trace = self._langfuse.trace(
            name=f"LLM: {model_name}",
            session_id=self.session_id,
            user_id=self.user_id,
            input={"prompts": [p[:500] for p in prompts]},
            tags=self.tags,
            metadata={**self.metadata, "model": model_name},
        )
        self._traces[rid] = trace
        self._generations[rid] = trace.generation(
            name=model_name,
            model=model_name,
            input={"prompts": [p[:500] for p in prompts]},
        )

    def on_llm_end(
        self,
        response: LLMResult,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id)
        generation = self._generations.pop(rid, None)
        trace = self._traces.pop(rid, None)

        # Extract output text
        output_text = ""
        if response and response.generations:
            for gen_list in response.generations:
                for gen in gen_list:
                    output_text += gen.text if gen.text else str(gen.message.content) if hasattr(gen, 'message') else ""

        # Extract model name from response
        model_name = self._model_names.pop(rid, None)
        if response and response.llm_output:
            model_name = (
                response.llm_output.get("model_name")
                or response.llm_output.get("model")
                or model_name
            )

        # Extract token usage for cost calculation
        usage = self._extract_usage(response)

        if generation:
            end_kwargs: dict[str, Any] = {
                "output": output_text[:2000] if output_text else str(response)[:2000],
                "level": "DEFAULT",
            }
            if model_name:
                end_kwargs["model"] = model_name
            if usage:
                end_kwargs["usage"] = usage
            generation.end(**end_kwargs)

        if trace:
            update_kwargs: dict[str, Any] = {
                "output": output_text[:500] if output_text else None,
            }
            if model_name:
                update_kwargs["metadata"] = {**self.metadata, "model": model_name}
            trace.update(**update_kwargs)

        logger.info(
            f"Langfuse generation: model={model_name}, "
            f"tokens={usage if usage else 'n/a'}"
        )

    def on_llm_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id)
        generation = self._generations.pop(rid, None)
        trace = self._traces.pop(rid, None)
        self._model_names.pop(rid, None)
        if generation:
            generation.end(level="ERROR", status_message=str(error))
        if trace:
            trace.update(output=str(error)[:2000], level="ERROR")

    def on_chain_start(
        self,
        serialized: dict[str, Any],
        inputs: dict[str, Any],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        if not self._langfuse:
            return
        rid = str(run_id)
        chain_name = serialized.get("name", serialized.get("id", ["Chain"])[-1])
        trace = self._langfuse.trace(
            name=f"Chain: {chain_name}",
            session_id=self.session_id,
            user_id=self.user_id,
            tags=self.tags,
            metadata=self.metadata,
        )
        self._traces[rid] = trace
        self._spans[rid] = trace.span(
            name=chain_name,
            input=str(inputs)[:500],
        )

    def on_chain_end(
        self,
        outputs: dict[str, Any],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id)
        span = self._spans.pop(rid, None)
        self._traces.pop(rid, None)
        if span:
            span.end(output=str(outputs)[:2000], level="DEFAULT")

    def on_chain_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id)
        span = self._spans.pop(rid, None)
        self._traces.pop(rid, None)
        if span:
            span.end(level="ERROR", status_message=str(error))

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        if not self._langfuse:
            return
        rid = str(run_id)
        tool_name = serialized.get("name", "tool")
        trace = self._langfuse.trace(
            name=f"Tool: {tool_name}",
            session_id=self.session_id,
            user_id=self.user_id,
            input=input_str[:500],
            tags=self.tags + ["tool"],
            metadata={**self.metadata, "tool_name": tool_name},
        )
        self._traces[rid] = trace
        self._spans[rid] = trace.span(
            name=tool_name,
            input=input_str[:500],
        )

    def on_tool_end(
        self,
        output: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id)
        span = self._spans.pop(rid, None)
        self._traces.pop(rid, None)
        if span:
            span.end(output=str(output)[:2000], level="DEFAULT")

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        rid = str(run_id)
        span = self._spans.pop(rid, None)
        self._traces.pop(rid, None)
        if span:
            span.end(level="ERROR", status_message=str(error))

    def flush(self) -> None:
        if self._langfuse:
            try:
                self._langfuse.flush()
            except Exception as e:
                logger.error(f"Error flushing Langfuse: {e}")


def get_langfuse_handler(
    session_id: str | None = None,
    user_id: str | None = None,
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None
) -> LangfuseCallbackHandler | None:
    """
    Create and configure a Langfuse callback handler for LangChain.

    Returns:
        Configured LangfuseCallbackHandler or None if not configured.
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
        handler = LangfuseCallbackHandler(
            secret_key=secret_key,
            public_key=public_key,
            host=host,
            session_id=session_id,
            user_id=user_id,
            tags=tags or ["data-scientist-agent"],
            metadata=metadata or {},
        )
        logger.info("Langfuse callback handler initialized successfully")
        return handler

    except Exception as e:
        logger.error(f"Failed to initialize Langfuse handler: {e}")
        return None


class LangfuseTracer:
    """Context manager for Langfuse tracing."""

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
            self.handler.flush()

    def get_callbacks(self) -> list:
        if self.handler:
            return [self.handler]
        return []

    def get_config(self) -> dict[str, Any]:
        return {"callbacks": self.get_callbacks()}


def create_trace_config(
    session_id: str | None = None,
    user_id: str | None = None,
    run_name: str | None = None,
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Create a LangChain config dictionary with Langfuse tracing."""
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
    """Decorator to add Langfuse tracing to a function."""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            trace_name = name or func.__name__
            config = create_trace_config(
                run_name=trace_name,
                tags=tags,
                metadata=metadata
            )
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
