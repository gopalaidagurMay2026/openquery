"""Compatibility alias for Stateful SQLite 3-Tier & Multi-Session Memory."""

from app.services.memory_store import (
    DEFAULT_AUTO_SCRIPTS_DIR,
    DEFAULT_DB_PATH,
    DEFAULT_DOC_CACHE_DIR,
    MemoryStore,
    compute_similarity,
    get_memory_store,
    normalize_query_text,
    sha256_file,
    tokenize_meaningful,
)

__all__ = [
    "DEFAULT_AUTO_SCRIPTS_DIR",
    "DEFAULT_DB_PATH",
    "DEFAULT_DOC_CACHE_DIR",
    "MemoryStore",
    "compute_similarity",
    "get_memory_store",
    "normalize_query_text",
    "sha256_file",
    "tokenize_meaningful",
]
