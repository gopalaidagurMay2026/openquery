from fastapi import APIRouter
from app.services.cache import get_cache

router = APIRouter()


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    checks = {}
    
    # Check database
    try:
        from app.core.database import async_session
        from sqlalchemy import text
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "healthy"
    except Exception:
        checks["database"] = "unavailable"
    
    # API is always healthy if it responds
    checks["api"] = "healthy"
    
    # Cache stats
    cache = get_cache()
    checks["cache"] = cache.stats()
    
    all_healthy = True  # DB is optional — app works fine without it
    
    return {
        "status": "healthy" if all_healthy else "degraded",
        "checks": checks,
    }
