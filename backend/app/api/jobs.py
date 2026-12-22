"""Background job progress & stall monitoring API endpoints."""

from fastapi import APIRouter, HTTPException

from app.services.job_monitor import get_job_monitor

router = APIRouter()


@router.get("/api/jobs/status")
async def jobs_status():
    """Return status, elapsed time, and stall diagnostics for all tracked jobs/daemons."""
    return get_job_monitor().get_status_dict()


@router.post("/api/jobs/check")
async def check_jobs_now():
    """Run immediate progress/stall evaluation across all jobs and daemons."""
    return await get_job_monitor().check_all_jobs()


@router.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    """Cancel an active tracked background job if running."""
    monitor = get_job_monitor()
    if not monitor.cancel_job(job_id):
        raise HTTPException(status_code=404, detail=f"Cancellable running job not found: {job_id}")
    return {"cancelled": job_id, "status": monitor.get_status_dict()}
