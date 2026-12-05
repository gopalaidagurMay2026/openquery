"""
Discovery API endpoints.
Run free model auto-discovery and expose the model registry.
"""

from fastapi import APIRouter
from app.services.model_discovery import get_discovery

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


@router.post("/scan")
async def run_discovery():
    """Trigger a full discovery scan across all configured providers."""
    discovery = get_discovery()
    results = await discovery.run_discovery()
    return results


@router.get("/models")
async def list_discovered_models():
    """List all discovered and validated free models."""
    discovery = get_discovery()
    stats = discovery.get_registry_stats()
    models = discovery.get_best_free_models(count=50)
    return {
        "stats": stats,
        "models": [
            {
                "provider": m.provider,
                "model_id": m.model_id,
                "name": m.name,
                "context_length": m.context_length,
                "is_validated": m.is_validated,
                "latency_ms": round(m.latency_ms, 1),
                "tokens_per_sec": round(m.tokens_per_sec, 1),
                "last_validated": m.last_validated,
                "tier": m.tier,
            }
            for m in models
        ]
    }


@router.get("/stats")
async def discovery_stats():
    """Get registry statistics."""
    discovery = get_discovery()
    return discovery.get_registry_stats()
