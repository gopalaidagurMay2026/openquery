"""Background Schedulers: 4h Local Ollama Memory Summarizer & 12h New-Model Radar."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional

import httpx

from app.services.memory_store import get_memory_store
from app.services.model_discovery import get_discovery

FOUR_HOURS_SECONDS = 4 * 3600
TWELVE_HOURS_SECONDS = 12 * 3600


class StudioScheduler:
    """Coordinates 4h local Ollama summarization and 12h free-model discovery radar."""

    def __init__(self):
        self.last_summary_run: Optional[str] = None
        self.last_radar_run: Optional[str] = None
        self.known_free_models: set[str] = set()
        self._summary_task: Optional[asyncio.Task] = None
        self._radar_task: Optional[asyncio.Task] = None

    async def summarize_unsummarized(self, limit: int = 10) -> Dict[str, Any]:
        """Compress unsummarized query entries using local RTX 5090 Ollama (0 cloud tokens)."""
        store = get_memory_store()
        updated = 0
        rows: List[Dict[str, Any]] = []

        with store._lock:
            conn = store._connect()
            try:
                rows = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT id, raw_query, full_response FROM query_summaries "
                        "WHERE summarized_by_local = 0 AND status = 'ACTIVE' "
                        "ORDER BY updated_at DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                ]
            finally:
                conn.close()

        ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        for row in rows:
            raw_q = row["raw_query"]
            full_r = row["full_response"] or ""
            summary_text = ""
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        f"{ollama_url}/api/chat",
                        json={
                            "model": "qwen2.5:14b",
                            "stream": False,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": "Compress into 3 crisp bullet points (max 60 words total).",
                                },
                                {
                                    "role": "user",
                                    "content": f"Query: {raw_q}\nAnswer: {full_r[:1200]}",
                                },
                            ],
                        },
                        timeout=15.0,
                    )
                    resp.raise_for_status()
                    summary_text = resp.json().get("message", {}).get("content", "").strip()
            except Exception:
                # Deterministic fallback compression if Ollama busy
                lines = [ln.strip() for ln in full_r.splitlines() if ln.strip()]
                summary_text = "\n".join(f"- {ln[:100]}" for ln in lines[:3]) or f"- Answered: {raw_q[:80]}"

            if summary_text:
                with store._lock:
                    conn = store._connect()
                    try:
                        conn.execute(
                            "UPDATE query_summaries SET summary_3_bullets = ?, summarized_by_local = 1, "
                            "updated_at = ? WHERE id = ?",
                            (summary_text[:600], datetime.now(timezone.utc).isoformat(), row["id"]),
                        )
                        conn.commit()
                        updated += 1
                    finally:
                        conn.close()

        self.last_summary_run = datetime.now(timezone.utc).isoformat()
        return {"summarized": updated, "checked": len(rows), "last_run": self.last_summary_run}

    async def run_new_model_radar(self) -> Dict[str, Any]:
        """Scan discovery endpoints for newly released free models and alert UI notifications."""
        store = get_memory_store()
        discovery = get_discovery()
        scan_result: Dict[str, Any] = {}
        try:
            scan_result = await discovery.run_discovery()
        except Exception as exc:
            scan_result = {"error": str(exc)}

        models = discovery.get_best_free_models(count=50)
        current_ids = {f"{m.provider}:{m.model_id}" for m in models}
        newly_found = sorted(current_ids - self.known_free_models) if self.known_free_models else sorted(current_ids)[:3]
        self.known_free_models.update(current_ids)

        if newly_found:
            preview = ", ".join(newly_found[:4])
            store.add_notification(
                category="new_model",
                severity="info",
                title=f"New Free Models Radar ({len(newly_found)} detected)",
                message=f"Free endpoints discovered: {preview}",
                action_url="https://openrouter.ai/models?q=:free",
            )

        self.last_radar_run = datetime.now(timezone.utc).isoformat()
        return {
            "total_free_models": len(current_ids),
            "newly_detected": newly_found[:10],
            "scan": scan_result,
            "last_run": self.last_radar_run,
        }

    async def _periodic_loop(self, coro_factory, interval_seconds: int, initial_delay: int) -> None:
        await asyncio.sleep(initial_delay)
        while True:
            try:
                await coro_factory()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            await asyncio.sleep(interval_seconds)

    def start(
        self,
        summary_interval: int = FOUR_HOURS_SECONDS,
        radar_interval: int = TWELVE_HOURS_SECONDS,
    ) -> None:
        if self._summary_task is None or self._summary_task.done():
            self._summary_task = asyncio.create_task(
                self._periodic_loop(self.summarize_unsummarized, summary_interval, initial_delay=30)
            )
        if self._radar_task is None or self._radar_task.done():
            self._radar_task = asyncio.create_task(
                self._periodic_loop(self.run_new_model_radar, radar_interval, initial_delay=20)
            )

    async def stop(self) -> None:
        for task in (self._summary_task, self._radar_task):
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self._summary_task = None
        self._radar_task = None


_scheduler_instance: Optional[StudioScheduler] = None


def get_studio_scheduler() -> StudioScheduler:
    global _scheduler_instance
    if _scheduler_instance is None:
        _scheduler_instance = StudioScheduler()
    return _scheduler_instance
