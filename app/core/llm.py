import os
import time
import json
import requests
from typing import Any, Dict
from app.core.database import SessionLocal
from app.models.llm_call import LLMCall
from app.workflows import langfuse_client


OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
LLM_PRICE_PROMPT_PER_1K = os.environ.get("LLM_PRICE_PROMPT_PER_1K")
LLM_PRICE_COMPLETION_PER_1K = os.environ.get("LLM_PRICE_COMPLETION_PER_1K")
LLM_PRICING_JSON = os.environ.get("LLM_PRICING_JSON")


def _approx_tokens(text: str) -> int:
    return max(1, len(text.split()))


def _pricing_for_model(model: str) -> tuple[float, float] | None:
    try:
        if LLM_PRICE_PROMPT_PER_1K and LLM_PRICE_COMPLETION_PER_1K:
            return float(LLM_PRICE_PROMPT_PER_1K), float(LLM_PRICE_COMPLETION_PER_1K)
    except Exception:
        pass
    if LLM_PRICING_JSON:
        try:
            pricing = json.loads(LLM_PRICING_JSON)
            entry = pricing.get(model) or {}
            prompt_price = float(entry.get("prompt", 0))
            completion_price = float(entry.get("completion", 0))
            if prompt_price or completion_price:
                return prompt_price, completion_price
        except Exception:
            pass
    return None


def call_llm(prompt: str, project_id: str | None = None, agent_name: str | None = None) -> Dict[str, Any]:
    if not OPENAI_API_KEY:
        return {"ok": False, "error": "OPENAI_API_KEY not configured"}

    payload = {
        "model": OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": "You are a helpful documentation assistant."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
    started = time.time()
    resp = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload, timeout=30)
    latency_ms = int((time.time() - started) * 1000)
    if not resp.ok:
        return {"ok": False, "error": resp.text}
    data = resp.json()
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")

    usage = data.get("usage") or {}
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    total_tokens = usage.get("total_tokens")
    if total_tokens is None:
        total_tokens = _approx_tokens(prompt) + _approx_tokens(content)

    langfuse_client.log_event(project_id or "unknown", "llm.call", {"model": OPENAI_MODEL, "tokens": total_tokens})
    if project_id:
        langfuse_client.log_llm_call(project_id, OPENAI_MODEL, prompt, content, usage, latency_ms)

    cost = None
    pricing = _pricing_for_model(OPENAI_MODEL)
    if pricing and prompt_tokens is not None and completion_tokens is not None:
        prompt_price, completion_price = pricing
        cost = (prompt_tokens / 1000.0) * prompt_price + (completion_tokens / 1000.0) * completion_price

    if project_id:
        db = SessionLocal()
        try:
            db.add(
                LLMCall(
                    project_id=project_id,
                    agent_name=agent_name,
                    model=OPENAI_MODEL,
                    prompt=prompt,
                    response=content,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    cost=cost,
                    latency_ms=latency_ms,
                )
            )
            db.commit()
        finally:
            db.close()

    return {"ok": True, "content": content, "usage": usage, "latency_ms": latency_ms, "cost": cost}
