"""Key Watchdog & 1-click API key management endpoints."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.services.key_watchdog import get_key_watchdog
from app.services.providers import PROVIDER_REGISTRY, resolve_provider_name

router = APIRouter()


class ProbeRequest(BaseModel):
    provider: Optional[str] = None


class UpdateKeyRequest(BaseModel):
    provider: str
    api_key: str = ""


@router.get("/api/keys/status")
async def keys_status():
    """Return all 19 providers' health, spend-lock flags, masked keys, and renewal URLs."""
    return get_key_watchdog().get_status_dict()


@router.post("/api/keys/probe")
async def probe_keys(req: Optional[ProbeRequest] = None):
    """Probe one provider or all 19 providers immediately."""
    watchdog = get_key_watchdog()
    if req and req.provider:
        resolved = resolve_provider_name(req.provider)
        if resolved not in PROVIDER_REGISTRY:
            raise HTTPException(status_code=404, detail=f"Unknown provider: {req.provider}")
        await watchdog.probe_provider(resolved)
        return watchdog.get_status_dict()
    return await watchdog.probe_all_providers()


@router.post("/api/keys/update")
async def update_key(req: UpdateKeyRequest):
    """Update or clear a provider API key in backend/.env, reload env, reset breaker, and re-probe."""
    watchdog = get_key_watchdog()
    try:
        report = await watchdog.update_env_key(req.provider, req.api_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "updated": report.provider,
        "report": report.to_dict(),
        "status": watchdog.get_status_dict(),
    }
