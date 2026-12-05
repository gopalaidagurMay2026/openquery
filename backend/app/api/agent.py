"""Workspace Code & Shell Agent endpoint (sync & SSE streaming)."""

import asyncio
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.workspace_agent import DEFAULT_WORKSPACE_DIR, run_workspace_agent

router = APIRouter()


class AgentRunRequest(BaseModel):
    prompt: str
    workspace_dir: str = DEFAULT_WORKSPACE_DIR
    auto_approve_safe: bool = True
    max_steps: int = 120
    model: str = "coding"
    session_id: Optional[str] = None


class AgentRunResponse(BaseModel):
    answer: str
    steps: List[Dict[str, Any]]
    files_modified: List[str]
    provider: str
    model: str
    complexity_tier: str
    failover_used: bool
    latency_ms: float
    cost: float
    tokens_used: int
    file_snapshots: Dict[str, Optional[str]] = {}


@router.post("/api/agent/run", response_model=AgentRunResponse)
async def agent_run(req: AgentRunRequest):
    """Run bounded local coding/EDA/shell workspace agent inside approved workspace roots."""
    try:
        bounded_steps = max(1, min(int(req.max_steps or 120), 120))
        result = await run_workspace_agent(
            prompt=req.prompt,
            workspace_dir=req.workspace_dir,
            auto_approve_safe=req.auto_approve_safe,
            max_steps=bounded_steps,
            preferred_model=req.model,
            session_id=req.session_id,
        )
        return AgentRunResponse(**result.to_dict())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.post("/api/agent/stream")
async def agent_stream(req: AgentRunRequest):
    """Stream real-time SSE progress events (step_start, tool_call, tool_result, final)."""
    bounded_steps = max(1, min(int(req.max_steps or 120), 120))
    queue: asyncio.Queue[Optional[tuple[str, Dict[str, Any]]]] = asyncio.Queue()

    async def _callback(event_name: str, payload: Dict[str, Any]) -> None:
        await queue.put((event_name, payload))

    async def _worker() -> None:
        try:
            await run_workspace_agent(
                prompt=req.prompt,
                workspace_dir=req.workspace_dir,
                auto_approve_safe=req.auto_approve_safe,
                max_steps=bounded_steps,
                preferred_model=req.model,
                session_id=req.session_id,
                event_callback=_callback,
            )
        except Exception as exc:
            await queue.put(("error", {"error": str(exc)}))
        finally:
            await queue.put(None)

    async def _event_gen():
        task = asyncio.create_task(_worker())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                ev_name, data = item
                yield f"event: {ev_name}\ndata: {json.dumps(data)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
