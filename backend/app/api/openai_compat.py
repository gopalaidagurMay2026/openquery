from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from typing import Any, Dict, List, Optional
import json
import time
import uuid

from app.services.query_classifier import QueryClassifier
from app.services.provider_selector import ProviderSelector
from app.services.providers import (
    PROVIDER_ALIASES,
    PROVIDER_REGISTRY,
    ProviderResponse,
    get_configured_providers,
    get_provider,
    is_demo_response,
    resolve_provider_name,
)
from app.services.fallback import (
    AllProvidersFailedError,
    classify_exception,
    get_circuit_breaker,
    get_fallback_strategy,
)
from app.services.memory_store import get_memory_store

router = APIRouter()

MODEL_ALIASES = {
    "auto",
    "coding",
    "fast",
    "reasoning",
    "openquery-auto",
    "openquery-complex",
    "openquery-fast",
}


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: str
    content: Any = None
    name: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str = "auto"
    messages: List[ChatMessage]
    temperature: Optional[float] = 0.7
    max_tokens: Optional[int] = None
    max_completion_tokens: Optional[int] = None
    stream: Optional[bool] = False
    stream_options: Optional[Dict[str, Any]] = None
    tools: Optional[List[Dict[str, Any]]] = None
    tool_choice: Optional[Any] = None
    workspace: str = "general"


def _extract_last_user_text(messages: List[ChatMessage]) -> str:
    for msg in reversed(messages):
        if msg.role == "user":
            if isinstance(msg.content, str):
                return msg.content
            if isinstance(msg.content, list):
                return "\n".join(
                    item.get("text", "")
                    for item in msg.content
                    if isinstance(item, dict) and item.get("text")
                )
            return str(msg.content or "")
    return ""


def _parse_requested_model(model: str) -> tuple[Optional[str], Optional[str]]:
    """Return (explicit_provider, model_override) for non-alias model strings."""
    if not model or model in MODEL_ALIASES:
        return None, None
    if "/" in model:
        prefix, rest = model.split("/", 1)
        resolved_prefix = resolve_provider_name(prefix)
        if resolved_prefix in PROVIDER_REGISTRY:
            return resolved_prefix, rest or None
    resolved = resolve_provider_name(model)
    if resolved in PROVIDER_REGISTRY:
        return resolved, None
    return None, model


def _resolve_routing_plan(req: ChatCompletionRequest, last_user_text: str) -> Dict[str, Any]:
    classifier = QueryClassifier()
    classification = classifier.classify(last_user_text or "hello")
    selector = ProviderSelector()
    plan = selector.get_routing_plan(last_user_text or "hello", classification, max_providers=8)
    if req.model in ("coding", "reasoning", "openquery-complex"):
        plan["complexity_tier"] = "COMPLEX"
        plan["model_hints"]["ollama"] = "qwen2.5:32b"
        coding_first = [
            "google_vertex_adc",
            "google_ai_pro",
            "nvidia_nim",
            "openrouter_free",
            "google_ai_studio",
            "groq",
            "ollama",
        ]
        plan["providers"] = coding_first + [p for p in plan["providers"] if p not in coding_first]
    elif req.model in ("fast", "openquery-fast"):
        plan["complexity_tier"] = "SIMPLE"
        plan["model_hints"]["ollama"] = "qwen2.5:14b"
        fast_first = ["groq", "google_ai_studio", "openrouter_free", "nvidia_nim", "ollama"]
        plan["providers"] = fast_first + [p for p in plan["providers"] if p not in fast_first]
    elif req.tools and plan["complexity_tier"] == "SIMPLE":
        plan["complexity_tier"] = "COMPLEX"
        plan["model_hints"]["ollama"] = "qwen2.5:32b"
    return plan


def _build_candidates(req: ChatCompletionRequest, last_user_text: str) -> tuple[List[str], Optional[str], Optional[str]]:
    """Build ordered failover candidate list plus optional explicit (provider, model_override)."""
    explicit_provider, model_override = _parse_requested_model(req.model)
    strategy = get_fallback_strategy()

    if explicit_provider:
        preferred = [explicit_provider]
    else:
        preferred = _resolve_routing_plan(req, last_user_text)["providers"]

    candidates = strategy.build_candidate_list(preferred)
    return candidates, explicit_provider, model_override


def _normalize_message_dicts(messages: List[ChatMessage]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    for m in messages:
        d = m.model_dump(exclude_none=True)
        if "content" not in d and "tool_calls" not in d:
            d["content"] = ""
        normalized.append(d)
    return normalized


def _normalize_tool_calls(tool_calls: Optional[List[Dict[str, Any]]]) -> Optional[List[Dict[str, Any]]]:
    if not tool_calls:
        return None
    normalized = []
    for idx, tc in enumerate(tool_calls):
        item = dict(tc)
        item.setdefault("index", idx)
        item.setdefault("type", "function")
        item.setdefault("id", f"call_{uuid.uuid4().hex[:8]}")
        normalized.append(item)
    return normalized


def _format_sse_chunk(
    cid: str,
    created: int,
    model_label: str,
    delta: Dict[str, Any],
    finish_reason: Optional[str] = None,
    usage: Optional[Dict[str, Any]] = None,
) -> str:
    payload: Dict[str, Any] = {
        "id": cid,
        "object": "chat.completion.chunk",
        "created": created,
        "model": model_label,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
    }
    if usage is not None:
        payload["usage"] = usage
    return f"data: {json.dumps(payload)}\n\n"


@router.get("/v1/models")
async def list_models():
    now = int(time.time())
    models = [
        {"id": m, "object": "model", "created": now, "owned_by": "ai-query-router"}
        for m in (
            "openquery-auto",
            "openquery-complex",
            "openquery-fast",
            "auto",
            "coding",
            "fast",
            "reasoning",
        )
    ]
    for name in sorted(get_configured_providers()):
        models.append({"id": name, "object": "model", "created": now, "owned_by": name})
    return {"object": "list", "data": models}


@router.post("/v1/chat/completions")
async def chat_completions(req: ChatCompletionRequest):
    messages_dicts = _normalize_message_dicts(req.messages)
    last_user_text = _extract_last_user_text(req.messages)

    # Memory-first SQLite FTS5 pre-lookup for stateless OpenAI clients
    mem_store = get_memory_store()
    if last_user_text and not req.tools and not req.stream and req.model in MODEL_ALIASES:
        pre = mem_store.prelookup(last_user_text, workspace=req.workspace)
        if pre["mode"] == "exact_hit" and pre["exact_hit"]:
            hit = pre["exact_hit"]
            hit_text = hit.get("full_response") or hit["summary_3_bullets"]
            mem_store.add_tokens_saved(max(20, len(hit_text.split()) * 2))
            return {
                "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": f"openquery-memory/{hit.get('model_used') or 'sqlite-fts5'}",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": hit_text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            }
        if pre["mode"] == "context_inject" and pre["context_prompt"]:
            messages_dicts = [{"role": "system", "content": pre["context_prompt"]}] + messages_dicts

    candidates, explicit_provider, model_override = _build_candidates(req, last_user_text)
    model_hints = _resolve_routing_plan(req, last_user_text)["model_hints"] if not explicit_provider else {}
    max_tokens = req.max_tokens or req.max_completion_tokens
    temperature = req.temperature if req.temperature is not None else 0.7

    strategy = get_fallback_strategy()
    breaker = get_circuit_breaker()

    if req.stream:
        cid = f"chatcmpl-{uuid.uuid4().hex[:12]}"
        created = int(time.time())
        available = strategy._get_available_candidates(candidates)
        stream_errors: List[str] = []
        active_provider_name: Optional[str] = None
        active_model_name: str = req.model
        buffered_chunks: List[Dict[str, Any]] = []
        upstream_iter = None

        for name in available:
            provider = get_provider(name)
            if not provider.is_configured():
                stream_errors.append(f"{name}: not configured (Demo Mode)")
                continue
            override = (
                model_override
                if (explicit_provider == name and model_override)
                else model_hints.get(name)
            )
            try:
                gen = provider.stream_chat(
                    messages_dicts,
                    tools=req.tools,
                    tool_choice=req.tool_choice,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    model=override,
                )
                first_chunk = await anext(gen)
                if first_chunk.get("content") and is_demo_response(first_chunk["content"]):
                    stream_errors.append(f"{name}: Demo Mode response")
                    breaker.record_failure(name, "demo_mode")
                    await gen.aclose()
                    continue
                active_provider_name = name
                active_model_name = first_chunk.get("model") or override or provider.model
                buffered_chunks.append(first_chunk)
                upstream_iter = gen
                breaker.record_success(name)
                break
            except StopAsyncIteration:
                stream_errors.append(f"{name}: empty stream")
                breaker.record_failure(name, "empty_stream")
            except Exception as exc:
                status_code, reason = classify_exception(exc)
                stream_errors.append(f"{name}: {reason}")
                breaker.record_failure(name, reason, status_code)

        if active_provider_name is None or upstream_iter is None:
            raise HTTPException(
                status_code=503,
                detail=f"All providers failed or hit rate limits: {'; '.join(stream_errors[:6])}",
            )

        model_label = f"{active_provider_name}/{active_model_name}"
        include_usage = bool((req.stream_options or {}).get("include_usage"))

        async def event_stream():
            sent_role = False
            last_finish: Optional[str] = None
            last_usage: Optional[Dict[str, Any]] = None
            try:
                async def _iter_all():
                    for item in buffered_chunks:
                        yield item
                    async for item in upstream_iter:
                        yield item

                async for chunk in _iter_all():
                    delta: Dict[str, Any] = {}
                    if not sent_role:
                        delta["role"] = "assistant"
                        sent_role = True
                    if chunk.get("content") is not None:
                        delta["content"] = chunk["content"]
                    if chunk.get("tool_calls"):
                        delta["tool_calls"] = _normalize_tool_calls(chunk["tool_calls"])
                    finish = chunk.get("finish_reason")
                    if finish:
                        last_finish = finish
                    if chunk.get("usage"):
                        last_usage = chunk["usage"]
                    if delta or finish:
                        yield _format_sse_chunk(cid, created, model_label, delta, finish)

                if last_finish is None:
                    yield _format_sse_chunk(cid, created, model_label, {}, "stop")
                if include_usage and last_usage is not None:
                    yield _format_sse_chunk(cid, created, model_label, {}, None, usage=last_usage)
                yield "data: [DONE]\n\n"
            finally:
                await upstream_iter.aclose()

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    async def _run_provider(name: str) -> ProviderResponse:
        provider = get_provider(name)
        override = (
            model_override
            if (explicit_provider == name and model_override)
            else model_hints.get(name)
        )
        return await provider.execute_chat(
            messages_dicts,
            tools=req.tools,
            tool_choice=req.tool_choice,
            temperature=temperature,
            max_tokens=max_tokens,
            model=override,
        )

    try:
        response, used_provider, _errors = await strategy.execute_with_fallback(
            candidates, _run_provider
        )
    except AllProvidersFailedError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"All providers failed or hit rate limits: {'; '.join(exc.errors[:6])}",
        )

    cid = f"chatcmpl-{uuid.uuid4().hex[:12]}"
    created = int(time.time())
    model_label = f"{used_provider}/{response.model}"
    assistant_msg: Dict[str, Any] = {
        "role": "assistant",
        "content": response.content if response.content else (None if response.tool_calls else ""),
    }
    if response.tool_calls:
        assistant_msg["tool_calls"] = _normalize_tool_calls(response.tool_calls)

    prompt_toks = response.prompt_tokens or max(1, len(last_user_text) // 4)
    completion_toks = response.completion_tokens or max(1, response.tokens_used)
    total_toks = response.tokens_used or (prompt_toks + completion_toks)

    return {
        "id": cid,
        "object": "chat.completion",
        "created": created,
        "model": model_label,
        "choices": [
            {
                "index": 0,
                "message": assistant_msg,
                "finish_reason": response.finish_reason or ("tool_calls" if response.tool_calls else "stop"),
            }
        ],
        "usage": {
            "prompt_tokens": prompt_toks,
            "completion_tokens": completion_toks,
            "total_tokens": total_toks,
        },
    }
