"""Lightweight zero-dependency Python SDK for OpenQuery Studio."""

from __future__ import annotations

import json
import os
import random
import time
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request


class OpenQueryError(RuntimeError):
    """Raised when OpenQuery API fails after retries."""


class OpenQueryClient:
    """Client for OpenQuery Studio (/api/query) with exponential backoff + jitter retries."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        workspace: str = "automation",
        max_attempts: int = 3,
        backoff_base: float = 0.4,
        timeout: float = 45.0,
    ):
        self.base_url = (base_url or os.getenv("OPENQUERY_URL") or "http://localhost:8000").rstrip("/")
        self.workspace = workspace
        self.max_attempts = max(1, int(max_attempts))
        self.backoff_base = float(backoff_base)
        self.timeout = float(timeout)

    def _sleep_backoff(self, attempt_index: int) -> None:
        delay = (self.backoff_base * (2 ** attempt_index)) + random.uniform(0.0, 0.25)
        time.sleep(delay)

    def _request_json(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        last_exc: Optional[Exception] = None
        req_timeout = float(timeout or self.timeout)

        for attempt in range(self.max_attempts):
            req = urllib.request.Request(url, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=req_timeout) as resp:
                    raw = resp.read().decode("utf-8")
                    return json.loads(raw) if raw.strip() else {}
            except urllib.error.HTTPError as exc:
                last_exc = exc
                err_body = exc.read().decode("utf-8", errors="replace")[:300]
                if exc.code >= 500 or exc.code == 429:
                    if attempt + 1 < self.max_attempts:
                        self._sleep_backoff(attempt)
                        continue
                raise OpenQueryError(f"HTTP {exc.code} from {path}: {err_body}") from exc
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
                last_exc = exc
                if attempt + 1 < self.max_attempts:
                    self._sleep_backoff(attempt)
                    continue
                raise OpenQueryError(f"Connection failure calling {url}: {exc}") from exc

        raise OpenQueryError(f"Failed after {self.max_attempts} attempts: {last_exc}")

    def _post_json(self, path: str, payload: Dict[str, Any], timeout: Optional[float] = None) -> Dict[str, Any]:
        return self._request_json("POST", path, payload=payload, timeout=timeout)

    def get_json(self, path: str, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self._request_json("GET", path, payload=None, timeout=timeout)

    def post_json(self, path: str, payload: Optional[Dict[str, Any]] = None, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self._request_json("POST", path, payload=payload or {}, timeout=timeout)

    def ask(
        self,
        query: str,
        complexity: Optional[str] = None,
        conversation_id: Optional[str] = None,
        workspace: Optional[str] = None,
        synthesis: bool = False,
        provider_preference: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute a query and return full OpenQuery metadata JSON."""
        payload: Dict[str, Any] = {
            "query": query,
            "workspace": workspace or self.workspace,
            "synthesis": synthesis,
        }
        if conversation_id:
            payload["conversation_id"] = conversation_id
        if session_id:
            payload["session_id"] = session_id
        if complexity:
            payload["complexity"] = complexity.upper()
        if provider_preference:
            payload["provider_preference"] = provider_preference
        return self._post_json("/api/query", payload)

    def agent_run(
        self,
        prompt: str,
        workspace_dir: Optional[str] = None,
        auto_approve_safe: bool = True,
        max_steps: int = 120,
        model: str = "coding",
        session_id: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Run the bounded workspace Code Agent via /api/agent/run."""
        payload: Dict[str, Any] = {
            "prompt": prompt,
            "workspace_dir": workspace_dir or os.getcwd(),
            "auto_approve_safe": auto_approve_safe,
            "max_steps": max_steps,
            "model": model,
        }
        if session_id:
            payload["session_id"] = session_id
        return self._post_json("/api/agent/run", payload, timeout=timeout or max(self.timeout, 120.0))

    def agent_stream(
        self,
        prompt: str,
        workspace_dir: Optional[str] = None,
        auto_approve_safe: bool = True,
        max_steps: int = 120,
        model: str = "coding",
        session_id: Optional[str] = None,
        on_event: Optional[Any] = None,
        stop_event: Optional[Any] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Stream real-time SSE events from POST /api/agent/stream and return final AgentRun dict."""
        payload: Dict[str, Any] = {
            "prompt": prompt,
            "workspace_dir": workspace_dir or os.getcwd(),
            "auto_approve_safe": auto_approve_safe,
            "max_steps": max_steps,
            "model": model,
        }
        if session_id:
            payload["session_id"] = session_id
        url = f"{self.base_url}/api/agent/stream"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            method="POST",
        )
        final_result: Dict[str, Any] = {}
        try:
            with urllib.request.urlopen(req, timeout=float(timeout or max(self.timeout, 180.0))) as resp:
                current_event = "message"
                for raw_line in resp:
                    if stop_event is not None and stop_event.is_set():
                        break
                    line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                    if not line:
                        current_event = "message"
                        continue
                    if line.startswith("event:"):
                        current_event = line.split(":", 1)[1].strip()
                    elif line.startswith("data:"):
                        raw_data = line.split(":", 1)[1].strip()
                        try:
                            data = json.loads(raw_data)
                        except Exception:
                            data = {"raw": raw_data}
                        if on_event is not None:
                            on_event(current_event, data)
                        if current_event == "error":
                            raise OpenQueryError(data.get("error", "Stream error"))
                        if current_event == "final" and isinstance(data, dict):
                            final_result = data.get("result") or data
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:300]
            raise OpenQueryError(f"HTTP {exc.code} from /api/agent/stream: {err_body}") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            raise OpenQueryError(f"Connection failure streaming {url}: {exc}") from exc
        return final_result

    def text(self, query: str, **kwargs: Any) -> str:
        """Execute a query and return only the response text string."""
        res = self.ask(query, **kwargs)
        return str(res.get("response", ""))

    def batch(self, queries: List[str], **kwargs: Any) -> List[Dict[str, Any]]:
        """Process multiple queries sequentially with shared client & workspace."""
        results: List[Dict[str, Any]] = []
        for q in queries:
            results.append(self.ask(q, **kwargs))
        return results


__all__ = ["OpenQueryClient", "OpenQueryError"]
