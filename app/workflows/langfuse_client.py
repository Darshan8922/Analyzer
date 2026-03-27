import os
import time

try:
    from langfuse import Langfuse
except Exception:  # pragma: no cover - optional dependency
    Langfuse = None

LANGFUSE_PUBLIC_KEY = os.environ.get("LANGFUSE_PUBLIC_KEY")
LANGFUSE_SECRET_KEY = os.environ.get("LANGFUSE_SECRET_KEY")
LANGFUSE_HOST = os.environ.get("LANGFUSE_HOST")

_client = None
if Langfuse and LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY:
    try:
        _client = Langfuse(
            public_key=LANGFUSE_PUBLIC_KEY,
            secret_key=LANGFUSE_SECRET_KEY,
            host=LANGFUSE_HOST,
        )
    except Exception:
        _client = None


def log_event(project_id: str, step: str, details: dict | None = None) -> None:
    if not _client:
        return
    try:
        trace = _client.trace(
            id=project_id,
            name="analysis",
            metadata={"project_id": project_id},
        )
        if hasattr(trace, "span"):
            span = trace.span(name=step, input=details or {})
            if hasattr(span, "end"):
                span.end(output=details or {})
        if hasattr(trace, "end"):
            trace.end()
    except Exception:
        pass


def log_llm_call(project_id: str, model: str, prompt: str, response: str, usage: dict | None, latency_ms: int) -> None:
    if not _client:
        return
    try:
        usage_payload = usage or {}
        generation = None
        if hasattr(_client, "generation"):
            generation = _client.generation(
                name="llm_call",
                model=model,
                input=prompt,
                output=response,
                metadata={"project_id": project_id},
                usage=usage_payload,
                start_time=time.time() - (latency_ms / 1000.0),
            )
        if generation and hasattr(generation, "end"):
            generation.end()
    except Exception:
        pass
