from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
import time
import uuid
import asyncio

from app.services.query_classifier import QueryClassifier
from app.services.provider_selector import ProviderSelector
from app.services.providers import get_provider, is_demo_response, get_configured_providers
from app.services.providers import ProviderResponse as ProviderResp
from app.services.quality_engine import QualityEngine
from app.services.prompt_optimizer import PromptOptimizer
from app.services.synthesis_engine import SynthesisEngine, SynthesisStrategy, ProviderResponse as SynthProviderResponse
from app.services.cache import get_cache
from app.services.conversation_memory import get_conversation_memory, Message
from app.services.fallback import (
    AllProvidersFailedError,
    classify_exception,
    get_circuit_breaker,
    get_fallback_strategy,
)
from app.services.memory_store import get_memory_store
from app.services.skill_forge import get_skill_forge
from app.core.auth import AuthUser, optional_auth

router = APIRouter()


class QueryRequest(BaseModel):
    query: str
    provider: str | None = None
    provider_preference: str | None = None
    synthesis: bool = False
    conversation_id: str | None = None  # For conversation continuity
    session_id: str | None = None  # Unified CLI/Studio multi-mode session ID
    workspace: str = "general"
    complexity: str | None = None  # Optional override: SIMPLE or COMPLEX


class QueryResponse(BaseModel):
    id: str
    response: str
    provider: str
    model: str
    cost: float
    latency: float
    tokens_used: int
    quality_score: float | None = None
    cached: bool = False
    user_id: str | None = None
    synthesis_used: bool = False
    synthesis_confidence: float | None = None
    providers_used: list[str] | None = None
    optimized: bool = False
    complexity_tier: str = "SIMPLE"
    failover_used: bool = False
    conversation_id: str | None = None
    workspace: str = "general"
    cached_memory: bool = False
    memory_context_used: bool = False
    intercepted_script: str | None = None


@router.post("/query", response_model=QueryResponse)
async def process_query(request: QueryRequest, user: Optional[AuthUser] = Depends(optional_auth)):
    """Process a query and return the optimal AI response."""

    cache = get_cache()
    memory = get_conversation_memory()

    # Resolve conversation ID & unified session ID
    conv_id = request.session_id or request.conversation_id or str(uuid.uuid4())
    session_id = request.session_id or request.conversation_id

    # Build context-aware cache key
    cache_key = memory.make_cache_key(conv_id, request.query)
    mem_store = get_memory_store()
    forge = get_skill_forge()

    hier_ctx = None
    if session_id:
        try:
            hier_ctx = mem_store.build_hierarchical_context(
                session_id, request.query, workspace=request.workspace, hot_window=3
            )
        except Exception:
            hier_ctx = None

    # 1. Skill Forge zero-token local script interception (only for unforced non-synthesis queries)
    if not request.provider and not request.synthesis:
        intercepted = forge.try_intercept(request.query, workspace=request.workspace)
        if intercepted:
            memory.add_message(conv_id, Message(role="user", content=request.query))
            memory.add_message(conv_id, Message(role="assistant", content=intercepted["output"]))
            if session_id:
                try:
                    mem_store.record_session_turn(
                        session_id=session_id,
                        mode="chat",
                        provider="local_skill_forge",
                        model=intercepted["script_name"],
                        user_prompt=request.query,
                        response_text=intercepted["output"],
                        workspace=request.workspace,
                    )
                except Exception:
                    pass
            return QueryResponse(
                id=str(uuid.uuid4()),
                response=intercepted["output"],
                provider="local_skill_forge",
                model=intercepted["script_name"],
                cost=0.0,
                latency=0.01,
                tokens_used=0,
                cached=True,
                workspace=request.workspace,
                cached_memory=False,
                intercepted_script=intercepted["script_name"],
                conversation_id=conv_id,
            )

    # 2. Memory-first SQLite FTS5 pre-lookup
    memory_context_used = False
    memory_context_prompt = ""
    if not request.provider and not request.synthesis:
        pre = mem_store.prelookup(request.query, workspace=request.workspace)
        if pre["mode"] == "exact_hit" and pre["exact_hit"]:
            hit = pre["exact_hit"]
            hit_text = hit.get("full_response") or hit["summary_3_bullets"]
            saved_est = max(25, len(hit_text.split()) * 2)
            mem_store.add_tokens_saved(saved_est)
            memory.add_message(conv_id, Message(role="user", content=request.query))
            memory.add_message(conv_id, Message(role="assistant", content=hit_text))
            if session_id:
                try:
                    mem_store.record_session_turn(
                        session_id=session_id,
                        mode="chat",
                        provider="openquery_memory",
                        model=hit.get("model_used") or "sqlite-fts5",
                        user_prompt=request.query,
                        response_text=hit_text,
                        workspace=request.workspace,
                    )
                except Exception:
                    pass
            return QueryResponse(
                id=str(uuid.uuid4()),
                response=hit_text,
                provider="openquery_memory",
                model=hit.get("model_used") or "sqlite-fts5",
                cost=0.0,
                latency=0.005,
                tokens_used=0,
                cached=True,
                workspace=request.workspace,
                cached_memory=True,
                memory_context_used=True,
                conversation_id=conv_id,
            )
        if pre["mode"] == "context_inject" and pre["context_prompt"]:
            memory_context_used = True
            memory_context_prompt = pre["context_prompt"]

    # Check in-memory cache (only for auto-routed, non-synthesis queries)
    if not request.provider and not request.synthesis:
        cached = cache.get(request.query, context_key=cache_key)
        if cached:
            cached["cached"] = True
            # Still add the messages to conversation memory
            memory.add_message(conv_id, Message(role="user", content=request.query))
            memory.add_message(conv_id, Message(role="assistant", content=cached["response"]))
            if session_id:
                try:
                    mem_store.record_session_turn(
                        session_id=session_id,
                        mode="chat",
                        provider=cached.get("provider", "cache"),
                        model=cached.get("model", "cached"),
                        user_prompt=request.query,
                        response_text=cached["response"],
                        workspace=request.workspace,
                    )
                except Exception:
                    pass
            return QueryResponse(**cached)

    start_time = time.time()

    # Add user message to memory
    memory.add_message(conv_id, Message(role="user", content=request.query))

    # Build context for provider (summary + recent messages)
    ctx = memory.build_context(conv_id)

    # Classify query (respecting explicit SIMPLE / COMPLEX override when provided)
    classifier = QueryClassifier()
    classification = classifier.classify(request.query)
    if request.complexity:
        from app.services.query_classifier import Complexity
        req_tier = request.complexity.strip().upper()
        if req_tier == "SIMPLE":
            classification.complexity = Complexity.SIMPLE
        elif req_tier == "COMPLEX":
            classification.complexity = Complexity.COMPLEX

    # Optimize prompt (with conversation context)
    optimizer = PromptOptimizer()
    optimized = optimizer.optimize(request.query, provider=request.provider)

    # Build the full prompt with 3-tier session memory or conversation history + optional SQLite project memory context
    history_parts = []
    if hier_ctx and hier_ctx.get("prompt_block"):
        memory_context_used = True
        history_parts.append(hier_ctx["prompt_block"])
    elif memory_context_prompt:
        history_parts.append(memory_context_prompt)
    if not (hier_ctx and hier_ctx.get("hot_turns")):
        if ctx.summary:
            history_parts.append(f"[Previous conversation summary]\n{ctx.summary}")
        for msg in (ctx.recent[:-1] if ctx.recent else []):  # Exclude the just-added user message
            role = "User" if msg.role == "user" else "Assistant"
            history_parts.append(f"{role}: {msg.content}")

    if history_parts:
        context_str = "\n".join(history_parts)
        prompt_to_send = f"{context_str}\n\nUser: {optimized.optimized}"
    else:
        prompt_to_send = optimized.optimized

    # Initialize shared fallback strategy and circuit breaker singletons
    fallback_strategy = get_fallback_strategy()
    circuit_breaker = get_circuit_breaker()

    # Complexity-aware smart provider selection
    selector = ProviderSelector()
    routing_plan = selector.get_routing_plan(request.query, classification, max_providers=8)
    if request.complexity and request.complexity.strip().upper() == "SIMPLE":
        routing_plan = {
            "complexity_tier": "SIMPLE",
            "providers": ["groq", "google_ai_studio", "openrouter_free", "nvidia_nim", "ollama"],
            "model_hints": {
                "groq": "openai/gpt-oss-120b",
                "google_ai_studio": "gemini-3.1-flash-lite",
                "ollama": "qwen2.5:14b",
            },
        }
    elif request.complexity and request.complexity.strip().upper() == "COMPLEX":
        routing_plan = {
            "complexity_tier": "COMPLEX",
            "providers": [
                "google_vertex_adc",
                "google_ai_pro",
                "nvidia_nim",
                "openrouter_free",
                "google_ai_studio",
                "groq",
                "ollama",
            ],
            "model_hints": {
                "google_vertex_adc": "gemini-2.5-pro",
                "google_ai_pro": "gemini-2.5-pro",
                "nvidia_nim": "nvidia/nemotron-3-ultra-550b-a55b",
                "openrouter_free": "nvidia/nemotron-3-ultra-550b-a55b:free",
                "google_ai_studio": "gemini-3.1-flash-lite",
                "groq": "openai/gpt-oss-120b",
                "ollama": "qwen2.5:32b",
            },
        }
    complexity_tier = routing_plan["complexity_tier"]
    model_hints = routing_plan["model_hints"]
    if request.provider:
        primary_providers = [request.provider]
    elif request.provider_preference:
        primary_providers = [request.provider_preference] + [
            p for p in routing_plan["providers"] if p != request.provider_preference
        ]
    else:
        primary_providers = routing_plan["providers"]

    # Build prioritized candidate list
    candidates = fallback_strategy.build_candidate_list(primary_or_preferred=primary_providers)
    if not candidates:
        raise HTTPException(status_code=503, detail="No candidate providers available")

    synthesis_result = None
    provider_names: list[str] = []
    failover_used = False

    if request.synthesis and len(candidates) > 1:
        async def _synth_run(provider_name: str):
            provider = get_provider(provider_name)
            resp = await provider.execute_chat(
                [{"role": "user", "content": prompt_to_send}],
                model=model_hints.get(provider_name),
            )
            if is_demo_response(resp):
                raise ValueError(f"{provider_name}: demo mode response")
            return resp, provider

        available_synth = [c for c in candidates if circuit_breaker.can_execute(c)] or candidates
        gather_targets = available_synth[:5]
        provider_responses = await asyncio.gather(
            *[_synth_run(name) for name in gather_targets], return_exceptions=True
        )

        successful_responses = []
        for name, item in zip(gather_targets, provider_responses):
            if isinstance(item, Exception):
                code, reason = classify_exception(item)
                circuit_breaker.record_failure(name, reason, code)
                continue
            resp, provider = item
            lat = time.time() - start_time
            cost = provider.estimate_cost(resp.tokens_used)
            successful_responses.append((name, resp, provider, lat, cost))
            circuit_breaker.record_success(name)

        if len(successful_responses) >= 2:
            quality_engine = QualityEngine()
            scored_responses = []
            for name, resp, provider, lat, cost in successful_responses:
                report = await quality_engine.evaluate(
                    response=resp.content, query=request.query, provider=name
                )
                scored_responses.append(SynthProviderResponse(
                    provider=name,
                    model=resp.model,
                    content=resp.content,
                    latency_ms=lat * 1000,
                    tokens_used=resp.tokens_used,
                    cost=cost,
                    quality_score=report.overall_score,
                ))

            try:
                synthesis_engine = SynthesisEngine(strategy=SynthesisStrategy.BEST_OF_N)
                synthesis_result = await synthesis_engine.synthesize(scored_responses, request.query)
                latency = time.time() - start_time
                best_provider = synthesis_result.selected_provider
                best_model = scored_responses[0].model
                total_tokens = sum(r.tokens_used for r in scored_responses)
                total_cost = synthesis_result.total_cost
                quality_score = synthesis_result.confidence
                response_content = synthesis_result.content
                provider_names = [r.provider for r in scored_responses]
            except Exception:
                best_scored = max(scored_responses, key=lambda r: r.quality_score or 0)
                latency = time.time() - start_time
                best_provider = best_scored.provider
                best_model = best_scored.model
                total_tokens = best_scored.tokens_used
                total_cost = best_scored.cost
                quality_score = best_scored.quality_score
                response_content = best_scored.content
                synthesis_result = None
                provider_names = [best_provider]
        else:
            # Fall back cleanly via FallbackStrategy single execution
            best_provider, best_model, total_tokens, total_cost, quality_score, response_content, latency, failover_used = (
                await _execute_single_with_fallback(
                    fallback_strategy, candidates, prompt_to_send, request.query, start_time, model_hints
                )
            )
            provider_names = [best_provider]
    else:
        best_provider, best_model, total_tokens, total_cost, quality_score, response_content, latency, failover_used = (
            await _execute_single_with_fallback(
                fallback_strategy, candidates, prompt_to_send, request.query, start_time, model_hints
            )
        )
        provider_names = [best_provider]

    query_id = str(uuid.uuid4())

    result = {
        "id": query_id,
        "response": response_content,
        "provider": best_provider,
        "model": best_model,
        "cost": total_cost,
        "latency": latency,
        "tokens_used": total_tokens,
        "quality_score": quality_score,
        "user_id": user.clerk_id if user else None,
        "synthesis_used": request.synthesis,
        "synthesis_confidence": synthesis_result.confidence if synthesis_result else None,
        "providers_used": provider_names if request.synthesis else None,
        "optimized": len(optimized.improvements) > 0,
        "complexity_tier": complexity_tier,
        "failover_used": failover_used,
        "conversation_id": conv_id,
        "workspace": request.workspace,
        "cached_memory": False,
        "memory_context_used": memory_context_used,
        "intercepted_script": None,
    }

    # Persist into openquery_memory.db + Skill Forge pattern detector
    try:
        bullet_lines = [ln.strip() for ln in response_content.splitlines() if ln.strip()][:3]
        summary_bullets = "\n".join(f"- {ln[:120]}" for ln in bullet_lines) or response_content[:240]
        mem_store.store_query_summary(
            raw_query=request.query,
            summary_3_bullets=summary_bullets,
            workspace=request.workspace,
            full_response=response_content,
            model_used=f"{best_provider}/{best_model}",
        )
        if session_id:
            mem_store.record_session_turn(
                session_id=session_id,
                mode="chat",
                provider=best_provider,
                model=best_model,
                user_prompt=request.query,
                response_text=response_content,
                workspace=request.workspace,
            )
        forge.observe_and_maybe_forge(
            request.query,
            summary_text=summary_bullets,
            workspace=request.workspace,
        )
    except Exception:
        pass

    # Add assistant response to memory
    memory.add_message(conv_id, Message(
        role="assistant",
        content=response_content,
        provider=best_provider,
        model=best_model,
    ))

    # Update summary if needed (non-blocking)
    if memory.should_summarize(conv_id):
        try:
            # Use fallback strategy for summarization
            summary_candidates = fallback_strategy.build_candidate_list(primary_or_preferred=['groq'])
            available = [c for c in summary_candidates if circuit_breaker.can_execute(c)]
            if not available:
                available = summary_candidates
            if available:
                summary_provider = get_provider(available[0])
                memory.summary_provider = summary_provider
                await memory.update_summary(conv_id)
        except Exception:
            pass  # Summary is optional, don't block the response

    # Cache (free, non-synthesis queries only, with context-aware key)
    if total_cost == 0.0 and not request.synthesis:
        cache.set(request.query, result, ttl=1800, context_key=cache_key)

    # Log for admin dashboard
    try:
        from app.api.admin import log_query
        log_query({
            "id": query_id,
            "query": request.query[:200],
            "provider": best_provider,
            "model": best_model,
            "latency": round(latency, 3),
            "cost": round(total_cost, 6),
            "tokens": total_tokens,
            "quality": quality_score,
            "cached": False,
            "forced": request.provider is not None,
            "synthesis": request.synthesis,
            "optimized": len(optimized.improvements) > 0,
        })
    except Exception:
        pass

    # Persist to database
    try:
        await _persist_query(query_id, request.query, best_provider, best_model,
                             total_cost, latency, total_tokens, quality_score,
                             user.clerk_id if user else None, request.synthesis)
    except Exception:
        pass

    return QueryResponse(**result)


async def _execute_single_with_fallback(
    fallback_strategy,
    candidates: list[str],
    prompt_to_send: str,
    original_query: str,
    start_time: float,
    model_hints: dict[str, str] | None = None,
):
    """Execute prompt across prioritized candidates with circuit breaking and demo filtering."""
    hints = model_hints or {}

    async def _runner(name: str) -> ProviderResp:
        provider = get_provider(name)
        hint = hints.get(name)
        if hint and hasattr(provider, "execute_chat"):
            return await provider.execute_chat([{"role": "user", "content": prompt_to_send}], model=hint)
        return await provider.execute(prompt_to_send)

    try:
        response, used_provider, errors = await fallback_strategy.execute_with_fallback(
            candidates, _runner
        )
    except AllProvidersFailedError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"All providers failed or hit rate limits: {'; '.join(exc.errors[:6])}",
        )

    latency = time.time() - start_time
    provider = get_provider(used_provider)
    cost = provider.estimate_cost(response.tokens_used)
    quality_engine = QualityEngine()
    quality_report = await quality_engine.evaluate(
        response=response.content, query=original_query, provider=used_provider
    )
    return (
        used_provider,
        response.model,
        response.tokens_used,
        cost,
        quality_report.overall_score,
        response.content,
        latency,
        bool(errors),
    )


async def _execute_provider(provider, name: str, query: str):
    """Execute a query against a provider and return (name, response, latency)."""
    start = time.time()
    try:
        response = await provider.execute(query)
        latency = time.time() - start
        return (name, response, latency)
    except Exception:
        return None


async def _persist_query(query_id, query_text, provider, model, cost, latency,
                         tokens, quality, user_id, synthesis):
    """Save query to database."""
    from app.core.database import async_session
    from app.models.query import Query
    from sqlalchemy import insert

    async with async_session() as session:
        q = Query(
            id=query_id,
            user_id=user_id or "anonymous",
            query_text=query_text,
            provider=provider,
            model=model,
            cost=cost,
            latency=latency,
            tokens_used=tokens,
            quality_score=quality,
            cached=False,
            status="completed",
        )
        session.add(q)
        await session.commit()