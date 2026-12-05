"""Periodic 5-minute Background Job & Stall Monitor for OpenQuery Studio."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import os
from pathlib import Path
import time
from typing import Any, Deque, Dict, List, Optional
import uuid

import httpx


DEFAULT_CHECK_INTERVAL_SECONDS = 300  # 5 minutes
DEFAULT_STALL_THRESHOLD_SECONDS = 300  # 5 minutes without progress/log growth


class JobStatus(str, Enum):
    RUNNING = "RUNNING"
    PROGRESSING = "PROGRESSING"
    STALLED = "STALLED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    STOPPED = "STOPPED"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _format_duration(seconds: float) -> str:
    secs = max(0, int(seconds))
    mins, rem = divmod(secs, 60)
    hrs, mins = divmod(mins, 60)
    if hrs:
        return f"{hrs}h {mins}m {rem}s"
    if mins:
        return f"{mins}m {rem}s"
    return f"{rem}s"


@dataclass
class JobRecord:
    job_id: str
    name: str
    kind: str  # daemon | agent | watchdog | command
    status: JobStatus = JobStatus.RUNNING
    started_at_ts: float = field(default_factory=time.time)
    started_at: str = field(default_factory=_now_iso)
    last_progress_ts: float = field(default_factory=time.time)
    last_heartbeat_at: str = field(default_factory=_now_iso)
    last_checked_at: Optional[str] = None
    last_progress_note: str = "Started"
    progress_counter: int = 0
    last_seen_counter: int = 0
    log_path: str = ""
    last_log_bytes: int = 0
    health_url: str = ""
    pid: Optional[int] = None
    stall_threshold_seconds: float = DEFAULT_STALL_THRESHOLD_SECONDS
    stall_reason: str = ""
    cancellable: bool = False

    def to_dict(self, now_ts: Optional[float] = None) -> Dict[str, Any]:
        now = now_ts or time.time()
        elapsed = round(max(0.0, now - self.started_at_ts), 1)
        idle = round(max(0.0, now - self.last_progress_ts), 1)
        data = asdict(self)
        data["status"] = self.status.value
        data["elapsed_seconds"] = elapsed
        data["elapsed_human"] = _format_duration(elapsed)
        data["idle_seconds"] = idle
        data["idle_human"] = _format_duration(idle)
        # Drop internal monotonic timestamps from external API shape
        data.pop("started_at_ts", None)
        data.pop("last_progress_ts", None)
        data.pop("last_seen_counter", None)
        return data


class JobMonitor:
    """Tracks background daemons, agent tasks, and detects stalls periodically."""

    def __init__(self, check_interval_seconds: int = DEFAULT_CHECK_INTERVAL_SECONDS):
        self.check_interval_seconds = check_interval_seconds
        self.last_check_at: Optional[str] = None
        self._jobs: Dict[str, JobRecord] = {}
        self._tasks: Dict[str, asyncio.Task] = {}
        self._history: Deque[Dict[str, Any]] = deque(maxlen=20)
        self._loop_task: Optional[asyncio.Task] = None
        self._check_lock = asyncio.Lock()
        self._register_builtin_daemons()

    def _register_builtin_daemons(self) -> None:
        self._jobs["daemon_backend"] = JobRecord(
            job_id="daemon_backend",
            name="OpenQuery FastAPI Backend (:8000)",
            kind="daemon",
            status=JobStatus.RUNNING,
            last_progress_note="Listening on port 8000",
            log_path="/tmp/openquery_backend.log",
            health_url="http://localhost:8000/health",
            pid=os.getpid(),
            stall_threshold_seconds=300.0,
        )
        self._jobs["daemon_frontend"] = JobRecord(
            job_id="daemon_frontend",
            name="OpenQuery Next.js Studio (:3000)",
            kind="daemon",
            status=JobStatus.RUNNING,
            last_progress_note="UI server on port 3000",
            log_path="/tmp/openquery_frontend.log",
            health_url="http://localhost:3000/dashboard",
            stall_threshold_seconds=300.0,
        )
        self._jobs["daemon_ollama"] = JobRecord(
            job_id="daemon_ollama",
            name="Local Ollama RTX 5090 (:11434)",
            kind="daemon",
            status=JobStatus.RUNNING,
            last_progress_note="Local inference server",
            health_url="http://localhost:11434/api/tags",
            stall_threshold_seconds=300.0,
        )
        self._jobs["watchdog_keys"] = JobRecord(
            job_id="watchdog_keys",
            name="6h Free-Tier Key Watchdog",
            kind="watchdog",
            status=JobStatus.RUNNING,
            last_progress_note="Scheduled 6-hour key verification",
            stall_threshold_seconds=22_500.0,
        )

    def register_job(
        self,
        name: str,
        kind: str = "agent",
        job_id: Optional[str] = None,
        log_path: str = "",
        health_url: str = "",
        pid: Optional[int] = None,
        stall_threshold_seconds: float = DEFAULT_STALL_THRESHOLD_SECONDS,
        task: Optional[asyncio.Task] = None,
        note: str = "Started",
    ) -> str:
        jid = job_id or f"{kind}_{uuid.uuid4().hex[:8]}"
        now = time.time()
        log_bytes = self._read_log_size(log_path)
        self._jobs[jid] = JobRecord(
            job_id=jid,
            name=name,
            kind=kind,
            status=JobStatus.RUNNING,
            started_at_ts=now,
            started_at=_now_iso(),
            last_progress_ts=now,
            last_heartbeat_at=_now_iso(),
            last_progress_note=note,
            log_path=log_path,
            last_log_bytes=log_bytes,
            health_url=health_url,
            pid=pid,
            stall_threshold_seconds=stall_threshold_seconds,
            cancellable=task is not None,
        )
        if task is not None:
            self._tasks[jid] = task
        self._prune_finished_jobs()
        return jid

    def heartbeat(self, job_id: str, note: str = "", increment: int = 1) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        now = time.time()
        job.progress_counter += increment
        job.last_progress_ts = now
        job.last_heartbeat_at = _now_iso()
        job.stall_reason = ""
        if note:
            job.last_progress_note = note[:240]
        if job.status in (JobStatus.RUNNING, JobStatus.STALLED):
            job.status = JobStatus.PROGRESSING

    def complete_job(self, job_id: str, note: str = "Completed") -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        now = time.time()
        job.status = JobStatus.COMPLETED
        job.last_progress_ts = now
        job.last_heartbeat_at = _now_iso()
        job.last_checked_at = _now_iso()
        job.stall_reason = ""
        job.cancellable = False
        if note:
            job.last_progress_note = note[:240]
        self._tasks.pop(job_id, None)

    def fail_job(self, job_id: str, reason: str) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        now = time.time()
        job.status = JobStatus.FAILED
        job.last_heartbeat_at = _now_iso()
        job.last_checked_at = _now_iso()
        job.stall_reason = (reason or "Failed")[:240]
        job.last_progress_note = f"Failed: {job.stall_reason}"
        job.cancellable = False
        self._tasks.pop(job_id, None)

    def cancel_job(self, job_id: str) -> bool:
        task = self._tasks.pop(job_id, None)
        job = self._jobs.get(job_id)
        if task and not task.done():
            task.cancel()
        if job and job.status in (JobStatus.RUNNING, JobStatus.PROGRESSING, JobStatus.STALLED):
            job.status = JobStatus.STOPPED
            job.last_progress_note = "Cancelled by user"
            job.cancellable = False
            return True
        return False

    def _prune_finished_jobs(self, max_finished: int = 20) -> None:
        finished = [
            j for j in self._jobs.values()
            if j.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.STOPPED)
        ]
        if len(finished) <= max_finished:
            return
        finished.sort(key=lambda j: j.started_at_ts)
        for old in finished[: len(finished) - max_finished]:
            self._jobs.pop(old.job_id, None)

    @staticmethod
    def _read_log_size(log_path: str) -> int:
        if not log_path:
            return 0
        try:
            return Path(log_path).stat().st_size
        except Exception:
            return 0

    @staticmethod
    def _pid_alive(pid: Optional[int]) -> Optional[bool]:
        if pid is None:
            return None
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    async def _probe_http(self, url: str) -> tuple[bool, str]:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(url, timeout=3.0)
            return (resp.status_code < 400, f"HTTP {resp.status_code}")
        except Exception as exc:
            return (False, str(exc)[:100])

    async def evaluate_job(self, job: JobRecord, now: Optional[float] = None) -> None:
        """Inspect a single job for log growth, HTTP health, counter deltas, or stall."""
        ts = now or time.time()
        iso = _now_iso()
        job.last_checked_at = iso

        if job.kind not in ("daemon", "watchdog") and job.status in (
            JobStatus.COMPLETED,
            JobStatus.FAILED,
            JobStatus.STOPPED,
        ):
            return

        if job.job_id == "watchdog_keys":
            try:
                from app.services.key_watchdog import get_key_watchdog
                wd = get_key_watchdog()
                task_alive = wd._task is not None and not wd._task.done()
                if task_alive:
                    job.status = JobStatus.RUNNING
                    job.last_progress_ts = ts
                    job.last_heartbeat_at = iso
                    job.stall_reason = ""
                    job.last_progress_note = f"Active (last probe: {wd.last_full_probe or 'pending'})"
                else:
                    job.status = JobStatus.STOPPED
                    job.stall_reason = "Watchdog loop not active"
            except Exception as exc:
                job.stall_reason = str(exc)[:120]
            return

        if job.kind == "daemon" and job.health_url:
            if job.job_id == "daemon_backend":
                job.status = JobStatus.RUNNING
                job.last_progress_ts = ts
                job.last_heartbeat_at = iso
                job.stall_reason = ""
                cur_bytes = self._read_log_size(job.log_path)
                job.last_log_bytes = cur_bytes
                job.last_progress_note = f"PID {job.pid} healthy (log {cur_bytes}B)"
                return

            ok, detail = await self._probe_http(job.health_url)
            cur_bytes = self._read_log_size(job.log_path)
            if ok:
                job.status = JobStatus.PROGRESSING if cur_bytes > job.last_log_bytes else JobStatus.RUNNING
                job.last_log_bytes = cur_bytes
                job.last_progress_ts = ts
                job.last_heartbeat_at = iso
                job.stall_reason = ""
                job.last_progress_note = f"{detail} healthy"
            else:
                idle = ts - job.last_progress_ts
                job.status = JobStatus.STALLED if idle >= job.stall_threshold_seconds else JobStatus.STOPPED
                job.stall_reason = f"Health check failed: {detail}"
                job.last_progress_note = job.stall_reason
            return

        # Active worker / agent / command jobs: check counter progress, log growth, or PID
        progressed = False
        if job.progress_counter > job.last_seen_counter:
            job.last_seen_counter = job.progress_counter
            progressed = True

        if job.log_path:
            cur_bytes = self._read_log_size(job.log_path)
            if cur_bytes > job.last_log_bytes:
                job.last_log_bytes = cur_bytes
                progressed = True

        alive = self._pid_alive(job.pid)
        if alive is False:
            job.status = JobStatus.STOPPED
            job.stall_reason = f"PID {job.pid} exited"
            job.last_progress_note = job.stall_reason
            return

        if progressed:
            job.status = JobStatus.PROGRESSING
            job.last_progress_ts = ts
            job.last_heartbeat_at = iso
            job.stall_reason = ""
            return

        idle = ts - job.last_progress_ts
        if idle >= job.stall_threshold_seconds:
            job.status = JobStatus.STALLED
            job.stall_reason = f"No progress/output for {_format_duration(idle)}"
        else:
            job.status = JobStatus.RUNNING

    async def check_all_jobs(self) -> Dict[str, Any]:
        """Run a stall/progress check across all registered jobs and record check history."""
        async with self._check_lock:
            now = time.time()
            await asyncio.gather(*(self.evaluate_job(j, now=now) for j in list(self._jobs.values())))
            self.last_check_at = _now_iso()
            status_dict = self.get_status_dict()
            self._history.appendleft(
                {
                    "checked_at": self.last_check_at,
                    "summary": status_dict["summary"],
                    "stalled_jobs": [
                        j["name"] for j in status_dict["jobs"] if j["status"] == JobStatus.STALLED.value
                    ],
                }
            )
            status_dict["check_history"] = list(self._history)
            return status_dict

    def get_status_dict(self) -> Dict[str, Any]:
        now = time.time()
        jobs = sorted(
            (j.to_dict(now_ts=now) for j in self._jobs.values()),
            key=lambda item: (item["kind"] != "agent", item["started_at"]),
            reverse=False,
        )
        counts = {s.value.lower(): 0 for s in JobStatus}
        for item in jobs:
            counts[item["status"].lower()] += 1
        counts["total"] = len(jobs)
        return {
            "check_interval_seconds": self.check_interval_seconds,
            "last_check_at": self.last_check_at,
            "summary": counts,
            "jobs": jobs,
            "check_history": list(self._history),
        }

    async def _periodic_runner(self) -> None:
        while True:
            try:
                await self.check_all_jobs()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            await asyncio.sleep(self.check_interval_seconds)

    def start_periodic_loop(self, interval_seconds: int = DEFAULT_CHECK_INTERVAL_SECONDS) -> None:
        self.check_interval_seconds = interval_seconds
        if self._loop_task is not None and not self._loop_task.done():
            return
        self._loop_task = asyncio.create_task(self._periodic_runner())

    async def stop_periodic_loop(self) -> None:
        if self._loop_task is not None and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        self._loop_task = None


_monitor_instance: Optional[JobMonitor] = None


def get_job_monitor() -> JobMonitor:
    global _monitor_instance
    if _monitor_instance is None:
        _monitor_instance = JobMonitor()
    return _monitor_instance
