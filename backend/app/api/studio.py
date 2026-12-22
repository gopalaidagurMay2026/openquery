"""Unified OpenQuery Studio API: memory, notifications, doc tools, Skill Forge & discovery radar."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.services.memory_store import get_memory_store
from app.services.scheduler import get_studio_scheduler
from scripts.doc_to_md import convert_to_markdown
from scripts.log_slicer import slice_log
from scripts.md_export import export_markdown
from scripts.md_lint_clean import lint_and_clean_markdown
from scripts.repo_digest import build_repo_digest

router = APIRouter()


class DocToMdRequest(BaseModel):
    input_path: str
    workspace: str = "general"
    out_path: Optional[str] = None
    force: bool = False


class MdExportRequest(BaseModel):
    input_md: str
    format: str = "html"
    out_path: Optional[str] = None


class MdLintRequest(BaseModel):
    path: str
    fix: bool = True


class RepoDigestRequest(BaseModel):
    path: str = "."
    max_lines: int = 38


class LogSliceRequest(BaseModel):
    log_path: str
    window: int = 15


class ToggleScriptRequest(BaseModel):
    approved: Optional[bool] = None
    pinned: Optional[bool] = None


class UpdateSettingsRequest(BaseModel):
    disk_cap_gb: Optional[float] = None
    auto_approve_scripts: Optional[bool] = None


class MarkReadRequest(BaseModel):
    notification_id: Optional[int] = None


@router.get("/api/memory/recent")
async def memory_recent(workspace: Optional[str] = None, limit: int = 20):
    store = get_memory_store()
    return {
        "settings": store.get_settings(),
        "items": store.list_recent_memories(workspace=workspace, limit=limit),
    }


@router.get("/api/memory/search")
async def memory_search(q: str, workspace: Optional[str] = None, limit: int = 10):
    store = get_memory_store()
    return {"items": store.search_memory(q, workspace=workspace, limit=limit)}


@router.post("/api/memory/summarize")
async def trigger_memory_summarize(session_id: Optional[str] = None):
    res = await get_studio_scheduler().summarize_unsummarized()
    if session_id:
        try:
            compacted = get_memory_store().compact_session(session_id, force=True)
            res = {**res, **compacted}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
    return res


class SessionUpsertRequest(BaseModel):
    session_id: str
    title: Optional[str] = None
    workspace: str = "general"
    workspace_dir: str = ""
    mode: str = "chat"
    model: str = "auto"


@router.get("/api/sessions")
async def list_sessions(limit: int = 50, workspace: Optional[str] = None):
    store = get_memory_store()
    return {"sessions": store.list_sessions(limit=limit, workspace=workspace)}


@router.post("/api/sessions")
async def upsert_session(req: SessionUpsertRequest):
    store = get_memory_store()
    return store.upsert_session(
        session_id=req.session_id,
        title=req.title,
        workspace=req.workspace,
        workspace_dir=req.workspace_dir,
        mode=req.mode,
        model=req.model,
    )


@router.get("/api/sessions/{session_ref}")
async def get_session(session_ref: str, hot_limit: int = 6):
    store = get_memory_store()
    sess = store.get_session(session_ref, hot_limit=hot_limit)
    if not sess:
        raise HTTPException(status_code=404, detail=f"Session not found: {session_ref}")
    return sess


@router.post("/api/sessions/{session_id}/compact")
async def compact_session(session_id: str, hot_window: int = 3):
    store = get_memory_store()
    try:
        return store.compact_session(session_id, hot_window=hot_window, force=True)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/api/notifications")
async def get_notifications(unread_only: bool = False):
    return get_memory_store().list_notifications(unread_only=unread_only)


@router.post("/api/notifications/read")
async def mark_notifications_read(req: Optional[MarkReadRequest] = None):
    count = get_memory_store().mark_notifications_read(req.notification_id if req else None)
    return {"marked_read": count, **get_memory_store().list_notifications()}


@router.post("/api/tools/doc-to-md")
async def api_doc_to_md(req: DocToMdRequest):
    try:
        return convert_to_markdown(req.input_path, workspace=req.workspace, out_path=req.out_path, force=req.force)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/tools/md-export")
async def api_md_export(req: MdExportRequest):
    try:
        return export_markdown(req.input_md, req.format, req.out_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/tools/md-lint")
async def api_md_lint(req: MdLintRequest):
    try:
        return lint_and_clean_markdown(req.path, fix=req.fix)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/tools/repo-digest")
async def api_repo_digest(req: RepoDigestRequest):
    try:
        return {"digest": build_repo_digest(req.path, max_lines=req.max_lines)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/tools/log-slice")
async def api_log_slice(req: LogSliceRequest):
    try:
        return {"slice": slice_log(req.log_path, window=req.window)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/api/scripts")
async def list_scripts():
    store = get_memory_store()
    return {
        "settings": store.get_settings(),
        "storage": store.get_storage_stats(),
        "scripts": store.list_auto_scripts(),
        "doc_cache": store.list_doc_cache(),
    }


@router.post("/api/scripts/{script_id}/toggle")
async def toggle_script(script_id: int, req: ToggleScriptRequest):
    updated = get_memory_store().update_auto_script_flags(
        script_id, approved=req.approved, pinned=req.pinned
    )
    if not updated:
        raise HTTPException(status_code=404, detail=f"Script not found: {script_id}")
    return {"script": updated}


@router.get("/api/storage/stats")
async def storage_stats():
    return get_memory_store().get_storage_stats()


@router.post("/api/storage/cleanup")
async def storage_cleanup(force: bool = True):
    return get_memory_store().run_lru_cleanup(force=force)


@router.post("/api/studio/settings")
async def update_studio_settings(req: UpdateSettingsRequest):
    store = get_memory_store()
    if req.disk_cap_gb is not None:
        store.update_setting("disk_cap_gb", req.disk_cap_gb)
    if req.auto_approve_scripts is not None:
        store.update_setting("auto_approve_scripts", req.auto_approve_scripts)
    return {"settings": store.get_settings(), "storage": store.get_storage_stats()}


@router.post("/api/discovery/radar")
async def trigger_discovery_radar():
    return await get_studio_scheduler().run_new_model_radar()
