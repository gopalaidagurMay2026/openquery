"""
Admin API endpoints for developer dashboard.
System health, provider management, cache control, query analytics.
"""

import os
import time
import json
from pathlib import Path
from fastapi import APIRouter
from app.services.cache import get_cache

router = APIRouter(prefix="/api/admin", tags=["admin"])

_start_time = time.time()

# In-memory query log (last 200 queries)
_query_log: list[dict] = []
MAX_LOG_SIZE = 200


def log_query(entry: dict):
    """Called by the query endpoint to record analytics."""
    _query_log.insert(0, entry)
    if len(_query_log) > MAX_LOG_SIZE:
        _query_log.pop()


@router.get("/overview")
async def system_overview():
    """Full system overview for the admin dashboard."""
    cache = get_cache()
    uptime = time.time() - _start_time

    # Provider key status
    provider_keys = {
        "google_ai_studio": "GOOGLE_AI_API_KEY",
        "groq": "GROQ_API_KEY",
        "openrouter_free": "OPENROUTER_API_KEY",
        "mistral": "MISTRAL_API_KEY",
        "cerebras": "CEREBRAS_API_KEY",
        "cloudflare_workers_ai": "CLOUDFLARE_API_TOKEN",
        "huggingface": "HUGGINGFACE_API_KEY",
        "nvidia_nim": "NVIDIA_API_KEY",
        "sambanova": "SAMBANOVA_API_KEY",
        "fireworks_ai": "FIREWORKS_API_KEY",
        "xai": "XAI_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "together_ai": "TOGETHER_API_KEY",
        "ai21_labs": "AI21_API_KEY",
        "freetheai": "FREETHEAI_API_KEY",
        "zerolimitai": "ZEROLIMITAI_API_KEY",
        "ollama": "OLLAMA_BASE_URL",
    }

    providers = []
    for name, env_var in provider_keys.items():
        val = os.getenv(env_var, "")
        configured = bool(val and val != f"your_{env_var.lower()}_here" and not val.startswith("sk_test"))
        providers.append({
            "name": name,
            "env_var": env_var,
            "configured": configured,
            "key_preview": f"{val[:8]}..." if configured and len(val) > 8 else ("***" if configured else ""),
        })

    configured_count = sum(1 for p in providers if p["configured"])

    # Database status
    db_status = "unavailable"
    try:
        from app.core.database import async_session
        from sqlalchemy import text
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
        db_status = "healthy"
    except Exception:
        db_status = "unavailable"

    return {
        "uptime_seconds": round(uptime, 1),
        "uptime_human": _format_uptime(uptime),
        "status": "healthy",
        "database": db_status,
        "cache": cache.stats(),
        "providers": providers,
        "providers_configured": configured_count,
        "providers_total": len(providers),
        "query_log_size": len(_query_log),
    }


@router.get("/providers")
async def list_providers():
    """List all providers with their tier and capability info."""
    provider_info = {
        "google_ai_studio": {"tier": "free", "speed": "fast", "quality": "high", "models": ["gemini-3.1-flash-lite", "gemini-2.0-flash"]},
        "groq": {"tier": "free", "speed": "fastest", "quality": "high", "models": ["llama-3.3-70b-versatile", "mixtral-8x7b-32768"]},
        "openrouter_free": {"tier": "free", "speed": "medium", "quality": "high", "models": ["nvidia/nemotron-3-super-120b-a12b:free"]},
        "mistral": {"tier": "free", "speed": "fast", "quality": "high", "models": ["codestral-latest", "mistral-small-latest"]},
        "cerebras": {"tier": "free", "speed": "fastest", "quality": "medium", "models": ["gpt-oss-120b", "llama-3.3-70b"]},
        "cloudflare_workers_ai": {"tier": "free", "speed": "fast", "quality": "medium", "models": ["@cf/meta/llama-3-8b-instruct"]},
        "huggingface": {"tier": "free", "speed": "medium", "quality": "medium", "models": ["meta-llama/Llama-3.1-8B-Instruct"]},
        "nvidia_nim": {"tier": "free", "speed": "fast", "quality": "high", "models": ["meta/llama-3.1-8b-instruct"]},
        "sambanova": {"tier": "free", "speed": "slow", "quality": "high", "models": ["Meta-Llama-3.3-70B-Instruct"]},
        "fireworks_ai": {"tier": "trial", "speed": "fast", "quality": "high", "models": ["accounts/fireworks/models/llama-v3p3-70b-instruct"]},
        "xai": {"tier": "trial", "speed": "fast", "quality": "high", "models": ["grok-2"]},
        "deepseek": {"tier": "paid", "speed": "medium", "quality": "high", "models": ["deepseek-chat", "deepseek-coder"]},
        "openai": {"tier": "paid", "speed": "fast", "quality": "highest", "models": ["gpt-4o", "gpt-4o-mini"]},
        "anthropic": {"tier": "paid", "speed": "fast", "quality": "highest", "models": ["claude-sonnet-4-20250514", "claude-3-haiku-20240307"]},
        "together_ai": {"tier": "paid", "speed": "medium", "quality": "high", "models": ["meta-llama/Llama-3-70b-chat-hf"]},
        "ai21_labs": {"tier": "paid", "speed": "medium", "quality": "high", "models": ["jamba-1.5-large"]},
        "freetheai": {"tier": "free", "speed": "slow", "quality": "low", "models": ["FreetheAI"]},
        "zerolimitai": {"tier": "free", "speed": "slow", "quality": "low", "models": ["ZeroLimit"]},
        "ollama": {"tier": "self-hosted", "speed": "varies", "quality": "varies", "models": ["llama3.1", "mistral"]},
    }

    env_map = {
        "google_ai_studio": "GOOGLE_AI_API_KEY",
        "groq": "GROQ_API_KEY",
        "openrouter_free": "OPENROUTER_API_KEY",
        "mistral": "MISTRAL_API_KEY",
        "cerebras": "CEREBRAS_API_KEY",
        "cloudflare_workers_ai": "CLOUDFLARE_API_TOKEN",
        "huggingface": "HUGGINGFACE_API_KEY",
        "nvidia_nim": "NVIDIA_API_KEY",
        "sambanova": "SAMBANOVA_API_KEY",
        "fireworks_ai": "FIREWORKS_API_KEY",
        "xai": "XAI_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "together_ai": "TOGETHER_API_KEY",
        "ai21_labs": "AI21_API_KEY",
        "freetheai": "FREETHEAI_API_KEY",
        "zerolimitai": "ZEROLIMITAI_API_KEY",
        "ollama": "OLLAMA_BASE_URL",
    }

    result = []
    for name, info in provider_info.items():
        env_var = env_map.get(name, "")
        val = os.getenv(env_var, "")
        configured = bool(val and val != f"your_{env_var.lower()}_here" and not val.startswith("sk_test"))
        result.append({
            "name": name,
            "tier": info["tier"],
            "speed": info["speed"],
            "quality": info["quality"],
            "models": info["models"],
            "configured": configured,
            "env_var": env_var,
        })

    return {"providers": result}


@router.post("/test-provider/{provider_name}")
async def test_provider(provider_name: str):
    """Quick test a single provider with a simple query."""
    try:
        from app.services.providers import get_provider
        provider = get_provider(provider_name)
        start = time.time()
        response = await provider.execute("Say hello in one sentence.")
        latency = time.time() - start
        return {
            "provider": provider_name,
            "status": "ok",
            "model": response.model,
            "latency": round(latency, 3),
            "response_preview": response.content[:200],
            "tokens": response.tokens_used,
            "cost": response.cost,
        }
    except Exception as e:
        return {
            "provider": provider_name,
            "status": "error",
            "error": str(e),
        }


@router.post("/cache/clear")
async def clear_cache():
    """Clear all cached query results."""
    cache = get_cache()
    old_stats = cache.stats()
    cache.clear()
    return {"message": "Cache cleared", "cleared_entries": old_stats["entries"]}


@router.get("/queries")
async def get_query_log(limit: int = 50):
    """Get recent query log."""
    return {"queries": _query_log[:limit], "total": len(_query_log)}


@router.get("/config")
async def get_config():
    """Get current app configuration (safe - no secrets)."""
    from app.core.config import settings
    return {
        "app_name": settings.APP_NAME,
        "version": settings.VERSION,
        "debug": settings.DEBUG,
        "cors_origins": settings.CORS_ORIGINS,
        "database_url": "***" if settings.DATABASE_URL else "not configured",
        "clerk_domain": settings.CLERK_DOMAIN or "not configured",
    }


def _format_uptime(seconds: float) -> str:
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    elif minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"
