"""Stateful SQLite Memory & Truth Store for OpenQuery Studio (openquery_memory.db)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "openquery_memory.db"
DEFAULT_DOC_CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "doc_cache"
DEFAULT_AUTO_SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "auto_scripts"

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "to", "for", "of", "in",
    "on", "at", "by", "with", "from", "and", "or", "what", "how", "why",
    "can", "you", "please", "me", "my", "this", "that", "it", "do", "does",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_query_text(text: str) -> str:
    """Normalize prompt text deterministically for hashing and pattern matching."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    return cleaned


def tokenize_meaningful(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9_]+", normalize_query_text(text)))
    return {t for t in tokens if len(t) > 1 and t not in _STOPWORDS}


def compute_similarity(a: str, b: str) -> float:
    """Compute normalized token/exact similarity in [0.0, 1.0]."""
    na, nb = normalize_query_text(a), normalize_query_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = tokenize_meaningful(na), tokenize_meaningful(nb)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    jaccard = inter / union
    # Containment boost when a compact query strongly overlaps stored query
    containment = inter / min(len(ta), len(tb))
    return round(min(0.99, (0.65 * jaccard) + (0.35 * containment)), 4)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class MemoryStore:
    """Thread-safe SQLite + FTS5 Truth Store partitioned by workspace."""

    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        doc_cache_dir: Path = DEFAULT_DOC_CACHE_DIR,
        auto_scripts_dir: Path = DEFAULT_AUTO_SCRIPTS_DIR,
    ):
        self.db_path = Path(db_path)
        self.doc_cache_dir = Path(doc_cache_dir)
        self.auto_scripts_dir = Path(auto_scripts_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.doc_cache_dir.mkdir(parents=True, exist_ok=True)
        self.auto_scripts_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS query_summaries (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        workspace TEXT NOT NULL DEFAULT 'general',
                        normalized_query TEXT NOT NULL,
                        raw_query TEXT NOT NULL,
                        summary_3_bullets TEXT NOT NULL,
                        full_response TEXT NOT NULL DEFAULT '',
                        key_decisions TEXT NOT NULL DEFAULT '',
                        file_refs TEXT NOT NULL DEFAULT '[]',
                        model_used TEXT NOT NULL DEFAULT '',
                        tokens_saved INTEGER NOT NULL DEFAULT 0,
                        summarized_by_local INTEGER NOT NULL DEFAULT 0,
                        status TEXT NOT NULL DEFAULT 'ACTIVE',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_qs_ws_norm
                        ON query_summaries(workspace, normalized_query);

                    CREATE VIRTUAL TABLE IF NOT EXISTS query_summaries_fts USING fts5(
                        normalized_query,
                        summary_3_bullets,
                        key_decisions,
                        workspace,
                        content='query_summaries',
                        content_rowid='id'
                    );

                    CREATE TRIGGER IF NOT EXISTS qs_ai AFTER INSERT ON query_summaries BEGIN
                        INSERT INTO query_summaries_fts(rowid, normalized_query, summary_3_bullets, key_decisions, workspace)
                        VALUES (new.id, new.normalized_query, new.summary_3_bullets, new.key_decisions, new.workspace);
                    END;
                    CREATE TRIGGER IF NOT EXISTS qs_ad AFTER DELETE ON query_summaries BEGIN
                        INSERT INTO query_summaries_fts(query_summaries_fts, rowid, normalized_query, summary_3_bullets, key_decisions, workspace)
                        VALUES ('delete', old.id, old.normalized_query, old.summary_3_bullets, old.key_decisions, old.workspace);
                    END;
                    CREATE TRIGGER IF NOT EXISTS qs_au AFTER UPDATE ON query_summaries BEGIN
                        INSERT INTO query_summaries_fts(query_summaries_fts, rowid, normalized_query, summary_3_bullets, key_decisions, workspace)
                        VALUES ('delete', old.id, old.normalized_query, old.summary_3_bullets, old.key_decisions, old.workspace);
                        INSERT INTO query_summaries_fts(rowid, normalized_query, summary_3_bullets, key_decisions, workspace)
                        VALUES (new.id, new.normalized_query, new.summary_3_bullets, new.key_decisions, new.workspace);
                    END;

                    CREATE TABLE IF NOT EXISTS doc_cache (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        workspace TEXT NOT NULL DEFAULT 'general',
                        source_path TEXT NOT NULL UNIQUE,
                        sha256_hash TEXT NOT NULL,
                        cached_md_path TEXT NOT NULL,
                        byte_size INTEGER NOT NULL DEFAULT 0,
                        access_count INTEGER NOT NULL DEFAULT 1,
                        last_accessed TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'ACTIVE',
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS task_patterns (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        workspace TEXT NOT NULL DEFAULT 'general',
                        signature TEXT NOT NULL UNIQUE,
                        sample_prompt TEXT NOT NULL,
                        tool_sequence TEXT NOT NULL DEFAULT '[]',
                        count INTEGER NOT NULL DEFAULT 1,
                        last_seen TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS auto_scripts (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        workspace TEXT NOT NULL DEFAULT 'general',
                        pattern_signature TEXT NOT NULL UNIQUE,
                        script_name TEXT NOT NULL,
                        script_path TEXT NOT NULL,
                        description TEXT NOT NULL DEFAULT '',
                        approved INTEGER NOT NULL DEFAULT 1,
                        pinned INTEGER NOT NULL DEFAULT 0,
                        execution_count INTEGER NOT NULL DEFAULT 0,
                        byte_size INTEGER NOT NULL DEFAULT 0,
                        self_test_status TEXT NOT NULL DEFAULT 'PASSED',
                        last_executed TEXT,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS notifications (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        category TEXT NOT NULL,
                        severity TEXT NOT NULL DEFAULT 'info',
                        title TEXT NOT NULL,
                        message TEXT NOT NULL,
                        action_url TEXT NOT NULL DEFAULT '',
                        provider TEXT NOT NULL DEFAULT '',
                        read INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS studio_settings (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS provider_quota_usage (
                        provider TEXT NOT NULL,
                        date_utc TEXT NOT NULL,
                        tokens_used_today INTEGER NOT NULL DEFAULT 0,
                        requests_used_today INTEGER NOT NULL DEFAULT 0,
                        header_remaining_tokens INTEGER,
                        header_limit_tokens INTEGER,
                        header_remaining_requests INTEGER,
                        header_limit_requests INTEGER,
                        reset_at TEXT NOT NULL DEFAULT '',
                        balance_remaining REAL,
                        balance_limit REAL,
                        source TEXT NOT NULL DEFAULT 'estimated_daily',
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (provider, date_utc)
                    );

                    CREATE TABLE IF NOT EXISTS sessions (
                        session_id TEXT PRIMARY KEY,
                        title TEXT NOT NULL DEFAULT 'New Session',
                        workspace TEXT NOT NULL DEFAULT 'general',
                        workspace_dir TEXT NOT NULL DEFAULT '',
                        active_mode TEXT NOT NULL DEFAULT 'CHAT',
                        active_model TEXT NOT NULL DEFAULT 'auto',
                        compacted_summary TEXT NOT NULL DEFAULT '',
                        compacted_up_to_turn INTEGER NOT NULL DEFAULT 0,
                        turn_count INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated_at DESC);

                    CREATE TABLE IF NOT EXISTS session_turns (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        turn_index INTEGER NOT NULL,
                        mode TEXT NOT NULL DEFAULT 'CHAT',
                        provider TEXT NOT NULL DEFAULT '',
                        model TEXT NOT NULL DEFAULT '',
                        user_prompt TEXT NOT NULL,
                        response_text TEXT NOT NULL DEFAULT '',
                        files_modified TEXT NOT NULL DEFAULT '[]',
                        commands_run TEXT NOT NULL DEFAULT '[]',
                        is_compacted INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_st_session_idx ON session_turns(session_id, turn_index);

                    CREATE VIRTUAL TABLE IF NOT EXISTS session_turns_fts USING fts5(
                        session_id UNINDEXED,
                        user_prompt,
                        response_text,
                        files_modified,
                        commands_run,
                        content='session_turns',
                        content_rowid='id'
                    );

                    CREATE TRIGGER IF NOT EXISTS st_ai AFTER INSERT ON session_turns BEGIN
                        INSERT INTO session_turns_fts(rowid, session_id, user_prompt, response_text, files_modified, commands_run)
                        VALUES (new.id, new.session_id, new.user_prompt, new.response_text, new.files_modified, new.commands_run);
                    END;
                    CREATE TRIGGER IF NOT EXISTS st_ad AFTER DELETE ON session_turns BEGIN
                        INSERT INTO session_turns_fts(session_turns_fts, rowid, session_id, user_prompt, response_text, files_modified, commands_run)
                        VALUES ('delete', old.id, old.session_id, old.user_prompt, old.response_text, old.files_modified, old.commands_run);
                    END;
                    CREATE TRIGGER IF NOT EXISTS st_au AFTER UPDATE ON session_turns BEGIN
                        INSERT INTO session_turns_fts(session_turns_fts, rowid, session_id, user_prompt, response_text, files_modified, commands_run)
                        VALUES ('delete', old.id, old.session_id, old.user_prompt, old.response_text, old.files_modified, old.commands_run);
                        INSERT INTO session_turns_fts(rowid, session_id, user_prompt, response_text, files_modified, commands_run)
                        VALUES (new.id, new.session_id, new.user_prompt, new.response_text, new.files_modified, new.commands_run);
                    END;
                    """
                )
                conn.execute(
                    "INSERT OR IGNORE INTO studio_settings(key, value) VALUES ('disk_cap_gb', '50')"
                )
                conn.execute(
                    "INSERT OR IGNORE INTO studio_settings(key, value) VALUES ('auto_approve_scripts', '1')"
                )
                conn.execute(
                    "INSERT OR IGNORE INTO studio_settings(key, value) VALUES ('tokens_saved_total', '0')"
                )
                conn.commit()
            finally:
                conn.close()

    # ── Settings ─────────────────────────────────────────────────────────────

    def get_settings(self) -> Dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT key, value FROM studio_settings").fetchall()
                raw = {r["key"]: r["value"] for r in rows}
                return {
                    "disk_cap_gb": max(1.0, min(100.0, float(raw.get("disk_cap_gb", "50")))),
                    "auto_approve_scripts": raw.get("auto_approve_scripts", "1") == "1",
                    "tokens_saved_total": int(raw.get("tokens_saved_total", "0")),
                }
            finally:
                conn.close()

    def update_setting(self, key: str, value: Any) -> Dict[str, Any]:
        if key == "disk_cap_gb":
            val_str = str(max(1.0, min(100.0, float(value))))
        elif key == "auto_approve_scripts":
            val_str = "1" if bool(value) else "0"
        else:
            val_str = str(value)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT INTO studio_settings(key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, val_str),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_settings()

    def add_tokens_saved(self, tokens: int) -> None:
        if tokens <= 0:
            return
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE studio_settings SET value = CAST(CAST(value AS INTEGER) + ? AS TEXT) "
                    "WHERE key = 'tokens_saved_total'",
                    (int(tokens),),
                )
                conn.commit()
            finally:
                conn.close()

    # ── Query Summaries + FTS5 Pre-Lookup ───────────────────────────────────

    def store_query_summary(
        self,
        raw_query: str,
        summary_3_bullets: str,
        workspace: str = "general",
        full_response: str = "",
        key_decisions: str = "",
        file_refs: Optional[List[str]] = None,
        model_used: str = "",
        tokens_saved: int = 0,
        summarized_by_local: bool = False,
    ) -> int:
        norm = normalize_query_text(raw_query)
        now = _now_iso()
        refs_json = json.dumps(file_refs or [])
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT id FROM query_summaries WHERE workspace = ? AND normalized_query = ? AND status = 'ACTIVE'",
                    (workspace, norm),
                ).fetchone()
                if existing:
                    conn.execute(
                        """
                        UPDATE query_summaries
                        SET summary_3_bullets = ?, full_response = ?, key_decisions = ?,
                            file_refs = ?, model_used = ?, tokens_saved = tokens_saved + ?,
                            summarized_by_local = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            summary_3_bullets,
                            full_response or summary_3_bullets,
                            key_decisions,
                            refs_json,
                            model_used,
                            int(tokens_saved),
                            1 if summarized_by_local else 0,
                            now,
                            existing["id"],
                        ),
                    )
                    conn.commit()
                    return int(existing["id"])

                cur = conn.execute(
                    """
                    INSERT INTO query_summaries (
                        workspace, normalized_query, raw_query, summary_3_bullets, full_response,
                        key_decisions, file_refs, model_used, tokens_saved, summarized_by_local,
                        status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
                    """,
                    (
                        workspace,
                        norm,
                        raw_query,
                        summary_3_bullets,
                        full_response or summary_3_bullets,
                        key_decisions,
                        refs_json,
                        model_used,
                        int(tokens_saved),
                        1 if summarized_by_local else 0,
                        now,
                        now,
                    ),
                )
                conn.commit()
                return int(cur.lastrowid)
            finally:
                conn.close()

    def search_memory(
        self,
        query: str,
        workspace: Optional[str] = None,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """Search active memory entries via FTS5 + fallback scan, scored by similarity."""
        tokens = sorted(tokenize_meaningful(query))
        with self._lock:
            conn = self._connect()
            try:
                rows: List[sqlite3.Row] = []
                if tokens:
                    fts_query = " OR ".join(f'"{t}"' for t in tokens[:8])
                    sql = (
                        "SELECT q.* FROM query_summaries q "
                        "JOIN query_summaries_fts f ON q.id = f.rowid "
                        "WHERE query_summaries_fts MATCH ? AND q.status = 'ACTIVE' "
                    )
                    params: List[Any] = [fts_query]
                    if workspace and workspace != "all":
                        sql += "AND q.workspace = ? "
                        params.append(workspace)
                    sql += "ORDER BY q.updated_at DESC LIMIT ?"
                    params.append(max(20, limit * 3))
                    rows = conn.execute(sql, params).fetchall()

                if not rows:
                    sql = "SELECT * FROM query_summaries WHERE status = 'ACTIVE' "
                    params = []
                    if workspace and workspace != "all":
                        sql += "AND workspace = ? "
                        params.append(workspace)
                    sql += "ORDER BY updated_at DESC LIMIT ?"
                    params.append(max(30, limit * 3))
                    rows = conn.execute(sql, params).fetchall()

                scored: List[Tuple[float, Dict[str, Any]]] = []
                for r in rows:
                    item = dict(r)
                    try:
                        item["file_refs"] = json.loads(item.get("file_refs") or "[]")
                    except Exception:
                        item["file_refs"] = []
                    sim = compute_similarity(query, item["raw_query"] or item["normalized_query"])
                    item["similarity"] = sim
                    scored.append((sim, item))
                scored.sort(key=lambda pair: (pair[0], pair[1]["updated_at"]), reverse=True)
                return [item for _, item in scored[:limit]]
            finally:
                conn.close()

    def prelookup(self, query: str, workspace: str = "general") -> Dict[str, Any]:
        """Memory-first pre-lookup: >=0.90 direct cache hit, 0.60-0.89 context injection."""
        matches = self.search_memory(query, workspace=workspace, limit=5)
        if not matches and workspace != "general":
            matches = self.search_memory(query, workspace=None, limit=5)

        if not matches:
            return {"mode": "miss", "exact_hit": None, "context_items": [], "context_prompt": ""}

        top = matches[0]
        if top["similarity"] >= 0.90:
            return {
                "mode": "exact_hit",
                "exact_hit": top,
                "context_items": matches[:3],
                "context_prompt": "",
            }

        related = [m for m in matches if 0.60 <= m["similarity"] < 0.90][:3]
        if related:
            lines = ["[SQLite Project Memory Context]"]
            for m in related:
                lines.append(f"- Q: {m['raw_query'][:80]} -> {m['summary_3_bullets'][:220]}")
            ctx = "\n".join(lines)[:800]  # <= ~200 tokens
            return {
                "mode": "context_inject",
                "exact_hit": None,
                "context_items": related,
                "context_prompt": ctx,
            }

        return {"mode": "miss", "exact_hit": None, "context_items": [], "context_prompt": ""}

    def list_recent_memories(self, workspace: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                if workspace and workspace != "all":
                    rows = conn.execute(
                        "SELECT * FROM query_summaries WHERE workspace = ? ORDER BY updated_at DESC LIMIT ?",
                        (workspace, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM query_summaries ORDER BY updated_at DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    try:
                        d["file_refs"] = json.loads(d.get("file_refs") or "[]")
                    except Exception:
                        d["file_refs"] = []
                    out.append(d)
                return out
            finally:
                conn.close()

    def mark_summaries_stale(self, file_ref: str) -> int:
        """Mark ACTIVE query summaries referencing a changed file as STALE."""
        needle = f"%{file_ref}%"
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    "UPDATE query_summaries SET status = 'STALE', updated_at = ? "
                    "WHERE status = 'ACTIVE' AND file_refs LIKE ?",
                    (_now_iso(), needle),
                )
                conn.commit()
                return int(cur.rowcount or 0)
            finally:
                conn.close()

    # ── Doc Cache + SHA-256 Stale Invalidation ──────────────────────────────

    def get_doc_cache(self, source_path: str) -> Optional[Dict[str, Any]]:
        src = str(Path(source_path).resolve())
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM doc_cache WHERE source_path = ?", (src,)
                ).fetchone()
                if not row:
                    return None
                entry = dict(row)
                src_p = Path(src)
                md_p = Path(entry["cached_md_path"])
                if not src_p.exists() or not md_p.exists():
                    conn.execute(
                        "UPDATE doc_cache SET status = 'STALE' WHERE id = ?", (entry["id"],)
                    )
                    conn.commit()
                    entry["status"] = "STALE"
                    return entry

                current_sha = sha256_file(src_p)
                if current_sha != entry["sha256_hash"]:
                    conn.execute(
                        "UPDATE doc_cache SET status = 'STALE' WHERE id = ?", (entry["id"],)
                    )
                    conn.commit()
                    entry["status"] = "STALE"
                    return entry

                conn.execute(
                    "UPDATE doc_cache SET access_count = access_count + 1, last_accessed = ? WHERE id = ?",
                    (_now_iso(), entry["id"]),
                )
                conn.commit()
                return entry
            finally:
                conn.close()

    def upsert_doc_cache(
        self, source_path: str, sha256_hash: str, cached_md_path: str, byte_size: int, workspace: str = "general"
    ) -> Dict[str, Any]:
        src = str(Path(source_path).resolve())
        now = _now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO doc_cache (workspace, source_path, sha256_hash, cached_md_path, byte_size, access_count, last_accessed, status, created_at)
                    VALUES (?, ?, ?, ?, ?, 1, ?, 'ACTIVE', ?)
                    ON CONFLICT(source_path) DO UPDATE SET
                        workspace = excluded.workspace,
                        sha256_hash = excluded.sha256_hash,
                        cached_md_path = excluded.cached_md_path,
                        byte_size = excluded.byte_size,
                        access_count = doc_cache.access_count + 1,
                        last_accessed = excluded.last_accessed,
                        status = 'ACTIVE'
                    """,
                    (workspace, src, sha256_hash, str(Path(cached_md_path).resolve()), int(byte_size), now, now),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM doc_cache WHERE source_path = ?", (src,)).fetchone()
                return dict(row)
            finally:
                conn.close()

    def list_doc_cache(self) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                return [
                    dict(r)
                    for r in conn.execute("SELECT * FROM doc_cache ORDER BY last_accessed DESC").fetchall()
                ]
            finally:
                conn.close()

    # ── Task Patterns & Auto Scripts ────────────────────────────────────────

    def record_task_pattern(
        self, signature: str, sample_prompt: str, tool_sequence: List[str], workspace: str = "general"
    ) -> Dict[str, Any]:
        now = _now_iso()
        seq_json = json.dumps(tool_sequence)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO task_patterns (workspace, signature, sample_prompt, tool_sequence, count, last_seen)
                    VALUES (?, ?, ?, ?, 1, ?)
                    ON CONFLICT(signature) DO UPDATE SET
                        count = task_patterns.count + 1,
                        sample_prompt = excluded.sample_prompt,
                        tool_sequence = excluded.tool_sequence,
                        last_seen = excluded.last_seen
                    """,
                    (workspace, signature, sample_prompt[:500], seq_json, now),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM task_patterns WHERE signature = ?", (signature,)
                ).fetchone()
                return dict(row)
            finally:
                conn.close()

    def register_auto_script(
        self,
        pattern_signature: str,
        script_name: str,
        script_path: str,
        description: str,
        workspace: str = "general",
        approved: bool = True,
        byte_size: int = 0,
        self_test_status: str = "PASSED",
    ) -> Dict[str, Any]:
        now = _now_iso()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO auto_scripts (
                        workspace, pattern_signature, script_name, script_path, description,
                        approved, pinned, execution_count, byte_size, self_test_status, last_executed, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?, ?, NULL, ?)
                    ON CONFLICT(pattern_signature) DO UPDATE SET
                        script_name = excluded.script_name,
                        script_path = excluded.script_path,
                        description = excluded.description,
                        byte_size = excluded.byte_size,
                        self_test_status = excluded.self_test_status
                    """,
                    (
                        workspace,
                        pattern_signature,
                        script_name,
                        script_path,
                        description,
                        1 if approved else 0,
                        int(byte_size),
                        self_test_status,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM auto_scripts WHERE pattern_signature = ?", (pattern_signature,)
                ).fetchone()
                return dict(row)
            finally:
                conn.close()

    def get_auto_script_by_signature(self, signature: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM auto_scripts WHERE pattern_signature = ?", (signature,)
                ).fetchone()
                return dict(row) if row else None
            finally:
                conn.close()

    def increment_script_execution(self, script_id: int) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE auto_scripts SET execution_count = execution_count + 1, last_executed = ? WHERE id = ?",
                    (_now_iso(), script_id),
                )
                conn.commit()
            finally:
                conn.close()

    def list_auto_scripts(self) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM auto_scripts ORDER BY execution_count DESC, created_at DESC"
                ).fetchall()
                out = []
                for r in rows:
                    d = dict(r)
                    d["approved"] = bool(d["approved"])
                    d["pinned"] = bool(d["pinned"])
                    out.append(d)
                return out
            finally:
                conn.close()

    def update_auto_script_flags(
        self, script_id: int, approved: Optional[bool] = None, pinned: Optional[bool] = None
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                if approved is not None:
                    conn.execute(
                        "UPDATE auto_scripts SET approved = ? WHERE id = ?",
                        (1 if approved else 0, script_id),
                    )
                if pinned is not None:
                    conn.execute(
                        "UPDATE auto_scripts SET pinned = ? WHERE id = ?",
                        (1 if pinned else 0, script_id),
                    )
                conn.commit()
                row = conn.execute("SELECT * FROM auto_scripts WHERE id = ?", (script_id,)).fetchone()
                if not row:
                    return None
                d = dict(row)
                d["approved"] = bool(d["approved"])
                d["pinned"] = bool(d["pinned"])
                return d
            finally:
                conn.close()

    # ── Notifications ───────────────────────────────────────────────────────

    def add_notification(
        self,
        category: str,
        title: str,
        message: str,
        severity: str = "info",
        action_url: str = "",
        provider: str = "",
    ) -> int:
        with self._lock:
            conn = self._connect()
            try:
                # Deduplicate identical unread alerts cleanly
                dup = conn.execute(
                    "SELECT id FROM notifications WHERE category = ? AND title = ? AND read = 0",
                    (category, title),
                ).fetchone()
                if dup:
                    conn.execute(
                        "UPDATE notifications SET message = ?, action_url = ?, severity = ?, created_at = ? WHERE id = ?",
                        (message, action_url, severity, _now_iso(), dup["id"]),
                    )
                    conn.commit()
                    return int(dup["id"])
                cur = conn.execute(
                    """
                    INSERT INTO notifications (category, severity, title, message, action_url, provider, read, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (category, severity, title, message, action_url, provider, _now_iso()),
                )
                conn.commit()
                return int(cur.lastrowid)
            finally:
                conn.close()

    def list_notifications(self, unread_only: bool = False, limit: int = 50) -> Dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                unread_count = conn.execute(
                    "SELECT COUNT(*) FROM notifications WHERE read = 0"
                ).fetchone()[0]
                sql = "SELECT * FROM notifications "
                if unread_only:
                    sql += "WHERE read = 0 "
                sql += "ORDER BY created_at DESC LIMIT ?"
                items = [dict(r) for r in conn.execute(sql, (limit,)).fetchall()]
                for item in items:
                    item["read"] = bool(item["read"])
                return {"unread_count": int(unread_count), "items": items}
            finally:
                conn.close()

    def mark_notifications_read(self, notification_id: Optional[int] = None) -> int:
        with self._lock:
            conn = self._connect()
            try:
                if notification_id is None:
                    cur = conn.execute("UPDATE notifications SET read = 1 WHERE read = 0")
                else:
                    cur = conn.execute("UPDATE notifications SET read = 1 WHERE id = ?", (notification_id,))
                conn.commit()
                return int(cur.rowcount or 0)
            finally:
                conn.close()

    # ── Storage Governance & LRU Cleanup ────────────────────────────────────

    def get_storage_stats(self) -> Dict[str, Any]:
        settings = self.get_settings()
        cap_bytes = int(settings["disk_cap_gb"] * (1024**3))
        doc_bytes = sum(
            p.stat().st_size for p in self.doc_cache_dir.rglob("*") if p.is_file()
        )
        script_bytes = sum(
            p.stat().st_size for p in self.auto_scripts_dir.rglob("*") if p.is_file()
        )
        total_bytes = doc_bytes + script_bytes
        return {
            "doc_cache_bytes": doc_bytes,
            "auto_scripts_bytes": script_bytes,
            "total_bytes": total_bytes,
            "total_mb": round(total_bytes / (1024**2), 3),
            "disk_cap_gb": settings["disk_cap_gb"],
            "disk_cap_bytes": cap_bytes,
            "usage_pct": round((total_bytes / cap_bytes) * 100, 4) if cap_bytes else 0.0,
        }

    def run_lru_cleanup(self, target_pct: float = 70.0, force: bool = False) -> Dict[str, Any]:
        """Evict oldest/least-used cached docs and unpinned scripts when over 80% or forced."""
        stats = self.get_storage_stats()
        cap_bytes = stats["disk_cap_bytes"]
        threshold_bytes = int(cap_bytes * 0.80)
        target_bytes = int(cap_bytes * (target_pct / 100.0))

        if not force and stats["total_bytes"] <= threshold_bytes:
            return {"cleaned": False, "freed_bytes": 0, "removed": [], "stats": stats}

        freed = 0
        removed: List[str] = []
        current_bytes = stats["total_bytes"]

        with self._lock:
            conn = self._connect()
            try:
                # 1. Evict doc_cache LRU first
                docs = conn.execute(
                    "SELECT id, source_path, cached_md_path, byte_size FROM doc_cache "
                    "ORDER BY access_count ASC, last_accessed ASC"
                ).fetchall()
                for d in docs:
                    if not force and current_bytes <= target_bytes:
                        break
                    if force and len(removed) >= max(1, len(docs) // 2) and current_bytes <= target_bytes:
                        break
                    md_p = Path(d["cached_md_path"])
                    f_size = md_p.stat().st_size if md_p.exists() else int(d["byte_size"] or 0)
                    if md_p.exists():
                        md_p.unlink(missing_ok=True)
                    conn.execute("DELETE FROM doc_cache WHERE id = ?", (d["id"],))
                    freed += f_size
                    current_bytes = max(0, current_bytes - f_size)
                    removed.append(str(md_p.name))
                    if force and current_bytes <= target_bytes and d["byte_size"] == 0:
                        break

                # 2. Evict unpinned rarely-used auto_scripts only if still over target
                if current_bytes > target_bytes:
                    scripts = conn.execute(
                        "SELECT id, script_path, script_name, byte_size FROM auto_scripts "
                        "WHERE pinned = 0 ORDER BY execution_count ASC, created_at ASC"
                    ).fetchall()
                    for s in scripts:
                        if current_bytes <= target_bytes:
                            break
                        sp = Path(s["script_path"])
                        f_size = sp.stat().st_size if sp.exists() else int(s["byte_size"] or 0)
                        if sp.exists():
                            sp.unlink(missing_ok=True)
                        conn.execute("DELETE FROM auto_scripts WHERE id = ?", (s["id"],))
                        freed += f_size
                        current_bytes = max(0, current_bytes - f_size)
                        removed.append(s["script_name"])

                conn.commit()
            finally:
                conn.close()

        if freed > 0:
            self.add_notification(
                category="storage_cleanup",
                severity="info",
                title="Storage LRU Cleanup Completed",
                message=f"Freed {freed} bytes across {len(removed)} cached artifact(s).",
            )
        return {
            "cleaned": freed > 0,
            "freed_bytes": freed,
            "removed": removed,
            "stats": self.get_storage_stats(),
        }

    # ── Provider Quota Usage & Live Rate-Limit Headers ───────────────────────

    @staticmethod
    def _today_utc() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    @staticmethod
    def _parse_int_header(headers: Dict[str, str], keys: Tuple[str, ...]) -> Optional[int]:
        lowered = {str(k).lower(): str(v).strip() for k, v in (headers or {}).items()}
        for k in keys:
            val = lowered.get(k)
            if val is not None:
                try:
                    return int(float(val))
                except Exception:
                    continue
        return None

    def record_provider_usage(
        self,
        provider: str,
        tokens_used: int = 0,
        requests_delta: int = 1,
        headers: Optional[Dict[str, str]] = None,
        balance_remaining: Optional[float] = None,
        balance_limit: Optional[float] = None,
        source: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Increment daily tokens/requests and persist captured rate-limit headers or API balance."""
        date_utc = self._today_utc()
        now = _now_iso()
        hdrs = headers or {}
        lowered = {str(k).lower(): str(v).strip() for k, v in hdrs.items()}

        rem_tok = self._parse_int_header(
            lowered, ("x-ratelimit-remaining-tokens", "x-ratelimit-remaining-tokens-day")
        )
        lim_tok = self._parse_int_header(
            lowered, ("x-ratelimit-limit-tokens", "x-ratelimit-limit-tokens-day")
        )
        rem_req = self._parse_int_header(
            lowered, ("x-ratelimit-remaining-requests", "x-ratelimit-remaining-requests-day")
        )
        lim_req = self._parse_int_header(
            lowered, ("x-ratelimit-limit-requests", "x-ratelimit-limit-requests-day")
        )
        reset_at = (
            lowered.get("x-ratelimit-reset-requests")
            or lowered.get("x-ratelimit-reset-tokens")
            or ""
        )

        inferred_source = source
        if not inferred_source:
            if balance_remaining is not None or balance_limit is not None:
                inferred_source = "api_balance"
            elif rem_tok is not None or rem_req is not None:
                inferred_source = "live_header"
            else:
                inferred_source = "estimated_daily"

        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT * FROM provider_quota_usage WHERE provider = ? AND date_utc = ?",
                    (provider, date_utc),
                ).fetchone()
                if existing:
                    ex = dict(existing)
                    new_tok = int(ex["tokens_used_today"] or 0) + max(0, int(tokens_used))
                    new_req = int(ex["requests_used_today"] or 0) + max(0, int(requests_delta))
                    conn.execute(
                        """
                        UPDATE provider_quota_usage SET
                            tokens_used_today = ?,
                            requests_used_today = ?,
                            header_remaining_tokens = COALESCE(?, header_remaining_tokens),
                            header_limit_tokens = COALESCE(?, header_limit_tokens),
                            header_remaining_requests = COALESCE(?, header_remaining_requests),
                            header_limit_requests = COALESCE(?, header_limit_requests),
                            reset_at = CASE WHEN ? != '' THEN ? ELSE reset_at END,
                            balance_remaining = COALESCE(?, balance_remaining),
                            balance_limit = COALESCE(?, balance_limit),
                            source = ?,
                            updated_at = ?
                        WHERE provider = ? AND date_utc = ?
                        """,
                        (
                            new_tok,
                            new_req,
                            rem_tok,
                            lim_tok,
                            rem_req,
                            lim_req,
                            reset_at,
                            reset_at,
                            balance_remaining,
                            balance_limit,
                            inferred_source,
                            now,
                            provider,
                            date_utc,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO provider_quota_usage (
                            provider, date_utc, tokens_used_today, requests_used_today,
                            header_remaining_tokens, header_limit_tokens,
                            header_remaining_requests, header_limit_requests,
                            reset_at, balance_remaining, balance_limit, source, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            provider,
                            date_utc,
                            max(0, int(tokens_used)),
                            max(0, int(requests_delta)),
                            rem_tok,
                            lim_tok,
                            rem_req,
                            lim_req,
                            reset_at,
                            balance_remaining,
                            balance_limit,
                            inferred_source,
                            now,
                        ),
                    )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM provider_quota_usage WHERE provider = ? AND date_utc = ?",
                    (provider, date_utc),
                ).fetchone()
                return dict(row)
            finally:
                conn.close()

    def get_provider_quota_usage(self, provider: str, date_utc: Optional[str] = None) -> Optional[Dict[str, Any]]:
        target_date = date_utc or self._today_utc()
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM provider_quota_usage WHERE provider = ? AND date_utc = ?",
                    (provider, target_date),
                ).fetchone()
                return dict(row) if row else None
            finally:
                conn.close()

    def get_all_quota_usage(self, date_utc: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        target_date = date_utc or self._today_utc()
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM provider_quota_usage WHERE date_utc = ?", (target_date,)
                ).fetchall()
                return {r["provider"]: dict(r) for r in rows}
            finally:
                conn.close()

    # ── Multi-Session & 3-Tier Hierarchical Memory (HOT / COMPACTED / FTS5) ──

    @staticmethod
    def _derive_session_title(prompt: str) -> str:
        line = " ".join((prompt or "").strip().splitlines()[:1])
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            return "New Session"
        return (line[:57] + "...") if len(line) > 60 else line

    def ensure_session(
        self,
        session_id: str,
        title: Optional[str] = None,
        workspace: str = "general",
        workspace_dir: str = "",
        mode: str = "chat",
        model: str = "auto",
    ) -> Dict[str, Any]:
        now = _now_iso()
        norm_mode = (mode or "chat").strip().lower()
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                if existing:
                    return dict(existing)
                conn.execute(
                    """
                    INSERT INTO sessions (
                        session_id, title, workspace, workspace_dir, active_mode, active_model,
                        compacted_summary, compacted_up_to_turn, turn_count, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, '', 0, 0, ?, ?)
                    """,
                    (
                        session_id,
                        title or "New Session",
                        workspace or "general",
                        workspace_dir or "",
                        norm_mode,
                        model or "auto",
                        now,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                return dict(row)
            finally:
                conn.close()

    def upsert_session(
        self,
        session_id: str,
        title: Optional[str] = None,
        workspace: str = "general",
        workspace_dir: str = "",
        mode: str = "chat",
        model: str = "auto",
    ) -> Dict[str, Any]:
        """Insert or update active session metadata (mode, model, workspace, updated_at)."""
        now = _now_iso()
        norm_mode = (mode or "chat").strip().lower()
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                if not existing:
                    conn.execute(
                        """
                        INSERT INTO sessions (
                            session_id, title, workspace, workspace_dir, active_mode, active_model,
                            compacted_summary, compacted_up_to_turn, turn_count, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, '', 0, 0, ?, ?)
                        """,
                        (
                            session_id,
                            title or "New Session",
                            workspace or "general",
                            workspace_dir or "",
                            norm_mode,
                            model or "auto",
                            now,
                            now,
                        ),
                    )
                else:
                    next_title = title if (title and title != "New Session") else existing["title"]
                    conn.execute(
                        """
                        UPDATE sessions
                        SET title = ?,
                            workspace = COALESCE(NULLIF(?, ''), workspace),
                            workspace_dir = COALESCE(NULLIF(?, ''), workspace_dir),
                            active_mode = ?,
                            active_model = ?,
                            updated_at = ?
                        WHERE session_id = ?
                        """,
                        (
                            next_title,
                            workspace or "",
                            workspace_dir or "",
                            norm_mode,
                            model or "auto",
                            now,
                            session_id,
                        ),
                    )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                return dict(row)
            finally:
                conn.close()

    def record_session_turn(
        self,
        session_id: str,
        mode: str,
        provider: str,
        model: str,
        user_prompt: str,
        response_text: str,
        files_modified: Optional[List[str]] = None,
        commands_run: Optional[List[str]] = None,
        workspace: str = "general",
        workspace_dir: str = "",
        auto_compact_chars: int = 6000,
        hot_window: int = 3,
    ) -> Dict[str, Any]:
        """Persist a [CHAT] or [AGENT] turn under unified session_id and auto-compact old turns."""
        now = _now_iso()
        norm_mode = (mode or "chat").strip().lower()
        files_list = list(files_modified or [])
        cmds_list = list(commands_run or [])
        files_json = json.dumps(files_list)
        cmds_json = json.dumps(cmds_list)

        with self._lock:
            conn = self._connect()
            try:
                sess = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                if not sess:
                    derived = self._derive_session_title(user_prompt)
                    conn.execute(
                        """
                        INSERT INTO sessions (
                            session_id, title, workspace, workspace_dir, active_mode, active_model,
                            compacted_summary, compacted_up_to_turn, turn_count, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, '', 0, 0, ?, ?)
                        """,
                        (session_id, derived, workspace or "general", workspace_dir or "", norm_mode, model, now, now),
                    )
                    turn_index = 1
                    new_title = derived
                else:
                    turn_index = int(sess["turn_count"]) + 1
                    new_title = sess["title"]
                    if not new_title or new_title == "New Session":
                        new_title = self._derive_session_title(user_prompt)

                conn.execute(
                    """
                    INSERT INTO session_turns (
                        session_id, turn_index, mode, provider, model, user_prompt,
                        response_text, files_modified, commands_run, is_compacted, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (
                        session_id,
                        turn_index,
                        norm_mode,
                        provider or "",
                        model or "",
                        user_prompt,
                        response_text or "",
                        files_json,
                        cmds_json,
                        now,
                    ),
                )
                conn.execute(
                    """
                    UPDATE sessions
                    SET title = ?, workspace = ?, workspace_dir = COALESCE(NULLIF(?, ''), workspace_dir),
                        active_mode = ?, active_model = ?, turn_count = ?, updated_at = ?
                    WHERE session_id = ?
                    """,
                    (
                        new_title,
                        workspace or "general",
                        workspace_dir or "",
                        norm_mode,
                        model or "auto",
                        turn_index,
                        now,
                        session_id,
                    ),
                )
                conn.commit()
            finally:
                conn.close()

        # Check auto-compaction threshold for uncompacted turns older than hot_window
        compaction = None
        if auto_compact_chars > 0:
            with self._lock:
                conn = self._connect()
                try:
                    uncompacted = conn.execute(
                        """
                        SELECT turn_index, LENGTH(user_prompt) + LENGTH(response_text) AS sz
                        FROM session_turns
                        WHERE session_id = ? AND is_compacted = 0
                        ORDER BY turn_index ASC
                        """,
                        (session_id,),
                    ).fetchall()
                    older = uncompacted[:-hot_window] if len(uncompacted) > hot_window else []
                    older_chars = sum(int(r["sz"] or 0) for r in older)
                finally:
                    conn.close()
            if older and older_chars >= auto_compact_chars:
                compaction = self.compact_session(session_id, hot_window=hot_window, force=False)

        return {
            "session_id": session_id,
            "turn_index": turn_index,
            "title": new_title,
            "compacted": compaction,
        }

    def compact_session(
        self,
        session_id: str,
        hot_window: int = 3,
        force: bool = True,
    ) -> Dict[str, Any]:
        """Compact older session turns into a dense structured checkpoint while preserving the hot window."""
        now = _now_iso()
        with self._lock:
            conn = self._connect()
            try:
                sess = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                if not sess:
                    raise ValueError(f"Session not found: {session_id}")

                rows = conn.execute(
                    """
                    SELECT * FROM session_turns
                    WHERE session_id = ? AND is_compacted = 0
                    ORDER BY turn_index ASC
                    """,
                    (session_id,),
                ).fetchall()

                keep_n = hot_window
                if force and len(rows) <= hot_window and len(rows) > 1:
                    keep_n = 1
                to_compact = rows[:-keep_n] if keep_n > 0 else rows
                if not to_compact and force and len(rows) == 1:
                    to_compact = rows

                existing_ckpt = sess["compacted_summary"] or ""
                if not to_compact:
                    return {
                        "session_id": session_id,
                        "compacted_turns": 0,
                        "chars_before": len(existing_ckpt),
                        "chars_after": len(existing_ckpt),
                        "tokens_saved": 0,
                        "compacted_summary": existing_ckpt,
                    }

                chars_before = len(existing_ckpt) + sum(
                    len(r["user_prompt"] or "") + len(r["response_text"] or "") for r in to_compact
                )

                decisions: List[str] = []
                files_all: List[str] = []
                cmds_all: List[str] = []
                open_items: List[str] = []

                if existing_ckpt:
                    for line in existing_ckpt.splitlines():
                        s = line.strip()
                        if s.startswith("- Goal & Decisions:"):
                            val = s.split(":", 1)[1].strip()
                            if val and val != "none":
                                decisions.append(val)
                        elif s.startswith("- Files Modified:"):
                            val = s.split(":", 1)[1].strip()
                            if val and val != "none":
                                files_all.extend(x.strip() for x in val.split(",") if x.strip())
                        elif s.startswith("- Commands & Outcomes:"):
                            val = s.split(":", 1)[1].strip()
                            if val and val != "none":
                                cmds_all.extend(x.strip() for x in val.split(";") if x.strip())

                for r in to_compact:
                    up = re.sub(r"\s+", " ", (r["user_prompt"] or "").strip())[:100]
                    ans_lines = [ln.strip() for ln in (r["response_text"] or "").splitlines() if ln.strip()]
                    first_ans = re.sub(r"\s+", " ", ans_lines[0])[:110] if ans_lines else ""
                    decisions.append(f"T{r['turn_index']}[{r['mode']}]: {up} -> {first_ans}")
                    try:
                        for f in json.loads(r["files_modified"] or "[]"):
                            if f not in files_all:
                                files_all.append(f)
                    except Exception:
                        pass
                    try:
                        for c in json.loads(r["commands_run"] or "[]"):
                            if c not in cmds_all:
                                cmds_all.append(c)
                    except Exception:
                        pass
                    if "next steps:" in (r["response_text"] or "").lower():
                        for ln in ans_lines:
                            if ln.lower().startswith("- next steps:") or ln.lower().startswith("next steps:"):
                                open_items.append(ln.split(":", 1)[1].strip()[:120])

                dec_str = " | ".join(decisions[-6:]) if decisions else "none"
                files_str = ", ".join(files_all[:20]) if files_all else "none"
                cmds_str = "; ".join(cmds_all[-10:]) if cmds_all else "none"
                open_str = " | ".join(open_items[-3:]) if open_items else "continue active workflow"

                checkpoint = (
                    "[Compacted Session Checkpoint]\n"
                    f"- Goal & Decisions: {dec_str}\n"
                    f"- Files Modified: {files_str}\n"
                    f"- Commands & Outcomes: {cmds_str}\n"
                    f"- Open Items: {open_str}"
                )
                chars_after = len(checkpoint)
                tokens_saved = max(0, (chars_before - chars_after) // 4)
                max_turn = max(int(r["turn_index"]) for r in to_compact)

                conn.execute(
                    """
                    UPDATE session_turns
                    SET is_compacted = 1
                    WHERE session_id = ? AND turn_index <= ?
                    """,
                    (session_id, max_turn),
                )
                conn.execute(
                    """
                    UPDATE sessions
                    SET compacted_summary = ?, compacted_up_to_turn = ?, updated_at = ?
                    WHERE session_id = ?
                    """,
                    (checkpoint, max(int(sess["compacted_up_to_turn"]), max_turn), now, session_id),
                )
                conn.commit()
            finally:
                conn.close()

        if tokens_saved > 0:
            self.add_tokens_saved(tokens_saved)

        return {
            "session_id": session_id,
            "compacted_turns": len(to_compact),
            "chars_before": chars_before,
            "chars_after": chars_after,
            "tokens_saved": tokens_saved,
            "compacted_summary": checkpoint,
        }

    def list_sessions(
        self,
        limit: int = 50,
        workspace: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List persistent sessions ordered by most recently updated."""
        with self._lock:
            conn = self._connect()
            try:
                sql = "SELECT * FROM sessions "
                params: List[Any] = []
                if workspace and workspace != "all":
                    sql += "WHERE workspace = ? "
                    params.append(workspace)
                sql += "ORDER BY updated_at DESC, rowid DESC LIMIT ?"
                params.append(max(1, int(limit or 50)))
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def get_session(self, session_ref: str, hot_limit: int = 6) -> Optional[Dict[str, Any]]:
        """Resolve a session by exact ID, unique ID prefix, or 1-based list index."""
        ref = (session_ref or "").strip()
        if not ref:
            return None
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?", (ref,)
                ).fetchone()
                if not row and ref.isdigit():
                    idx = int(ref)
                    if idx >= 1:
                        all_rows = conn.execute(
                            "SELECT * FROM sessions ORDER BY updated_at DESC, rowid DESC LIMIT 100"
                        ).fetchall()
                        if idx <= len(all_rows):
                            row = all_rows[idx - 1]
                if not row:
                    pref_rows = conn.execute(
                        "SELECT * FROM sessions WHERE session_id LIKE ? ORDER BY updated_at DESC LIMIT 2",
                        (f"{ref}%",),
                    ).fetchall()
                    if len(pref_rows) == 1:
                        row = pref_rows[0]
                if not row:
                    return None

                sess = dict(row)
                turns = conn.execute(
                    """
                    SELECT * FROM session_turns
                    WHERE session_id = ?
                    ORDER BY turn_index DESC
                    LIMIT ?
                    """,
                    (sess["session_id"], max(1, hot_limit)),
                ).fetchall()
                sess["recent_turns"] = [dict(t) for t in reversed(turns)]
                return sess
            finally:
                conn.close()

    def search_session_memory(
        self,
        query: str,
        session_id: Optional[str] = None,
        workspace: Optional[str] = None,
        exclude_min_turn: Optional[int] = None,
        limit: int = 2,
    ) -> List[Dict[str, Any]]:
        """Retrieve top-k FTS5 snippets from historical session turns."""
        tokens = sorted(tokenize_meaningful(query))
        if not tokens:
            return []
        fts_query = " OR ".join(f'"{t}"' for t in tokens[:8])
        with self._lock:
            conn = self._connect()
            try:
                sql = (
                    "SELECT st.*, s.workspace AS session_workspace "
                    "FROM session_turns st "
                    "JOIN session_turns_fts f ON st.id = f.rowid "
                    "JOIN sessions s ON s.session_id = st.session_id "
                    "WHERE session_turns_fts MATCH ? "
                )
                params: List[Any] = [fts_query]
                if session_id and exclude_min_turn is not None:
                    sql += "AND NOT (st.session_id = ? AND st.turn_index >= ?) "
                    params.extend([session_id, exclude_min_turn])
                if workspace and workspace not in ("all", ""):
                    sql += "AND (s.workspace = ? OR st.session_id = ?) "
                    params.extend([workspace, session_id or ""])
                sql += "ORDER BY bm25(session_turns_fts), st.created_at DESC LIMIT ?"
                params.append(max(1, limit))
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def build_hierarchical_context(
        self,
        session_id: Optional[str],
        current_prompt: str,
        workspace: str = "general",
        hot_window: int = 3,
    ) -> Dict[str, Any]:
        """Build 3-tier prompt context: Compacted Checkpoint + Hot Window (last 3) + FTS5 top-2 recall."""
        checkpoint = ""
        hot_turns: List[Dict[str, Any]] = []
        exclude_min_turn: Optional[int] = None

        if session_id:
            with self._lock:
                conn = self._connect()
                try:
                    sess = conn.execute(
                        "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
                    ).fetchone()
                    if sess:
                        checkpoint = sess["compacted_summary"] or ""
                        rows = conn.execute(
                            """
                            SELECT * FROM session_turns
                            WHERE session_id = ?
                            ORDER BY turn_index DESC
                            LIMIT ?
                            """,
                            (session_id, hot_window),
                        ).fetchall()
                        hot_turns = [dict(r) for r in reversed(rows)]
                        if hot_turns:
                            exclude_min_turn = min(int(r["turn_index"]) for r in hot_turns)
                finally:
                    conn.close()

        fts_hits = self.search_session_memory(
            current_prompt,
            session_id=session_id,
            workspace=workspace,
            exclude_min_turn=exclude_min_turn,
            limit=2,
        )

        sections: List[str] = []
        if checkpoint:
            sections.append(checkpoint)
        if fts_hits:
            recall_lines = ["[FTS5 Selective Historical Recall]"]
            for h in fts_hits:
                up = re.sub(r"\s+", " ", (h.get("user_prompt") or "").strip())[:120]
                ans = re.sub(r"\s+", " ", (h.get("response_text") or "").strip())[:180]
                recall_lines.append(
                    f"- Session {h['session_id'][:8]} T{h['turn_index']} ({str(h['mode']).upper()} {h['provider']}/{h['model']}): {up} => {ans}"
                )
            sections.append("\n".join(recall_lines))
        if hot_turns:
            hot_lines = [f"[Recent Session History (Last {len(hot_turns)} Turns)]"]
            for ht in hot_turns:
                up = (ht.get("user_prompt") or "").strip()[:500]
                ans = (ht.get("response_text") or "").strip()[:700]
                meta = f"Turn #{ht['turn_index']} | {str(ht['mode']).upper()} | {ht['provider']}/{ht['model']}"
                files = json.loads(ht.get("files_modified") or "[]")
                extra = f" | files={','.join(files)}" if files else ""
                hot_lines.append(f"<{meta}{extra}>\nUser: {up}\nAssistant: {ans}")
            sections.append("\n\n".join(hot_lines))

        return {
            "has_checkpoint": bool(checkpoint),
            "hot_turns": hot_turns,
            "fts_hits": fts_hits,
            "prompt_block": "\n\n".join(sections),
        }


_store_instance: Optional[MemoryStore] = None


def get_memory_store() -> MemoryStore:
    global _store_instance
    if _store_instance is None:
        _store_instance = MemoryStore()
    return _store_instance
