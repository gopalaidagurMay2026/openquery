"""
Free Model Auto-Discovery Service

Continuously discovers and validates free AI models from multiple aggregators.
This is the self-learning core — the product automatically finds new free models,
tests them, and adds them to the routing pool.
"""

import asyncio
import json
import time
import os
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict
from dotenv import load_dotenv
import httpx

# Load .env from backend directory (3 levels up from this file)
load_dotenv(Path(__file__).parent.parent.parent / ".env")


REGISTRY_PATH = Path(__file__).parent.parent.parent / "data" / "free_models.json"
DISCOVERY_INTERVAL = 3600  # Re-scan every hour


@dataclass
class DiscoveredModel:
    """A discovered free model from an aggregator."""
    provider: str          # e.g. "openrouter", "huggingface", "cerebras"
    model_id: str          # e.g. "nvidia/nemotron-3-super-120b-a12b:free"
    name: str              # Human-readable name
    endpoint: str          # API endpoint URL
    api_key_env: str       # Env var name for API key
    context_length: int    # Max context tokens
    is_free: bool          # Is it actually free?
    is_validated: bool     # Has it been tested successfully?
    last_validated: float  # Timestamp of last successful test
    latency_ms: float      # Average latency in ms
    tokens_per_sec: float  # Throughput
    tier: str              # "free", "trial", "paid"


class FreeModelDiscovery:
    """Discovers free models from aggregator APIs."""

    def __init__(self):
        self.registry_path = REGISTRY_PATH
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self._load_registry()

    def _load_registry(self):
        """Load existing model registry from disk."""
        if self.registry_path.exists():
            with open(self.registry_path) as f:
                data = json.load(f)
            self.models = {m["model_id"]: DiscoveredModel(**m) for m in data.get("models", [])}
        else:
            self.models = {}

    def _save_registry(self):
        """Save model registry to disk."""
        data = {
            "updated_at": time.time(),
            "count": len(self.models),
            "models": [asdict(m) for m in self.models.values()]
        }
        with open(self.registry_path, "w") as f:
            json.dump(data, f, indent=2)

    async def discover_openrouter_free(self, api_key: str) -> List[DiscoveredModel]:
        """Discover free models from OpenRouter."""
        models = []
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(
                    "https://openrouter.ai/api/v1/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                    timeout=15.0
                )
                r.raise_for_status()
                data = r.json()

                for m in data.get("data", []):
                    model_id = m["id"]
                    if ":free" not in model_id:
                        continue

                    pricing = m.get("pricing", {})
                    prompt_price = float(pricing.get("prompt", "1") or "1")
                    completion_price = float(pricing.get("completion", "1") or "1")

                    if prompt_price > 0 or completion_price > 0:
                        continue

                    models.append(DiscoveredModel(
                        provider="openrouter",
                        model_id=model_id,
                        name=m.get("name", model_id),
                        endpoint="https://openrouter.ai/api/v1/chat/completions",
                        api_key_env="OPENROUTER_API_KEY",
                        context_length=m.get("context_length", 4096),
                        is_free=True,
                        is_validated=False,
                        last_validated=0,
                        latency_ms=0,
                        tokens_per_sec=0,
                        tier="free"
                    ))
        except Exception as e:
            print(f"[Discovery] OpenRouter scan failed: {e}")
        return models

    async def discover_huggingface_free(self, api_key: str) -> List[DiscoveredModel]:
        """Discover free models from HuggingFace Inference Providers."""
        models = []
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(
                    "https://router.huggingface.co/v1/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                    timeout=15.0
                )
                r.raise_for_status()
                data = r.json()

                for m in data.get("data", []):
                    model_id = m["id"]
                    # Only include conversational/chat models
                    tags = m.get("tags", [])
                    pipeline = m.get("pipeline_tag", "")
                    if pipeline not in ("text-generation", "conversational", ""):
                        continue

                    models.append(DiscoveredModel(
                        provider="huggingface",
                        model_id=model_id,
                        name=model_id.split("/")[-1],
                        endpoint="https://router.huggingface.co/v1/chat/completions",
                        api_key_env="HUGGINGFACE_API_KEY",
                        context_length=m.get("context_length", 4096),
                        is_free=True,
                        is_validated=False,
                        last_validated=0,
                        latency_ms=0,
                        tokens_per_sec=0,
                        tier="free"
                    ))
        except Exception as e:
            print(f"[Discovery] HuggingFace scan failed: {e}")
        return models

    async def discover_cerebras_free(self, api_key: str) -> List[DiscoveredModel]:
        """Discover free models from Cerebras (all public models are free)."""
        models = []
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(
                    "https://api.cerebras.ai/v1/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                    timeout=15.0
                )
                r.raise_for_status()
                data = r.json()

                for m in data.get("data", []):
                    models.append(DiscoveredModel(
                        provider="cerebras",
                        model_id=m["id"],
                        name=m.get("id", ""),
                        endpoint="https://api.cerebras.ai/v1/chat/completions",
                        api_key_env="CEREBRAS_API_KEY",
                        context_length=8192,
                        is_free=True,
                        is_validated=False,
                        last_validated=0,
                        latency_ms=0,
                        tokens_per_sec=0,
                        tier="free"
                    ))
        except Exception as e:
            print(f"[Discovery] Cerebras scan failed: {e}")
        return models

    async def discover_nvidia_free(self, api_key: str) -> List[DiscoveredModel]:
        """Discover free models from NVIDIA NIM."""
        models = []
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(
                    "https://integrate.api.nvidia.com/v1/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                    timeout=15.0
                )
                r.raise_for_status()
                data = r.json()

                for m in data.get("data", []):
                    model_id = m["id"]
                    # Only include chat/llm models
                    if not any(k in model_id.lower() for k in ["llama", "nemotron", "mistral", "qwen", "gemma", "deepseek"]):
                        continue
                    if "embed" in model_id.lower() or "rerank" in model_id.lower():
                        continue

                    models.append(DiscoveredModel(
                        provider="nvidia_nim",
                        model_id=model_id,
                        name=model_id.split("/")[-1],
                        endpoint="https://integrate.api.nvidia.com/v1/chat/completions",
                        api_key_env="NVIDIA_API_KEY",
                        context_length=4096,
                        is_free=True,
                        is_validated=False,
                        last_validated=0,
                        latency_ms=0,
                        tokens_per_sec=0,
                        tier="free"
                    ))
        except Exception as e:
            print(f"[Discovery] NVIDIA NIM scan failed: {e}")
        return models

    async def validate_model(self, model: DiscoveredModel, api_key: str) -> bool:
        """Test a model with a simple query to verify it works."""
        if not api_key:
            return False

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        body = {
            "model": model.model_id,
            "messages": [{"role": "user", "content": "Say hello in one word."}],
            "max_tokens": 16
        }

        if model.provider == "openrouter":
            headers["HTTP-Referer"] = "https://ai-query-router.com"
            headers["X-Title"] = "AI Query Router"

        try:
            start = time.time()
            async with httpx.AsyncClient() as client:
                r = await client.post(model.endpoint, headers=headers, json=body, timeout=15.0)
                elapsed = (time.time() - start) * 1000

                if r.status_code == 200:
                    data = r.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    tokens = data.get("usage", {}).get("completion_tokens", 1)
                    tps = (tokens / elapsed * 1000) if elapsed > 0 else 0

                    model.is_validated = True
                    model.last_validated = time.time()
                    model.latency_ms = elapsed
                    model.tokens_per_sec = tps
                    return True
                else:
                    return False
        except Exception:
            return False

    async def run_discovery(self) -> Dict:
        """Run a full discovery cycle: scan all sources, validate new models."""
        results = {
            "scanned": 0,
            "new": 0,
            "validated": 0,
            "failed": 0,
            "total_in_registry": 0,
            "sources": {}
        }

        # Load API keys
        sources = []
        openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
        hf_key = os.getenv("HUGGINGFACE_API_KEY", "")
        cerebras_key = os.getenv("CEREBRAS_API_KEY", "")
        nvidia_key = os.getenv("NVIDIA_API_KEY", "")

        if openrouter_key:
            sources.append(("openrouter", self.discover_openrouter_free(openrouter_key), openrouter_key))
        if hf_key:
            sources.append(("huggingface", self.discover_huggingface_free(hf_key), hf_key))
        if cerebras_key:
            sources.append(("cerebras", self.discover_cerebras_free(cerebras_key), cerebras_key))
        if nvidia_key:
            sources.append(("nvidia_nim", self.discover_nvidia_free(nvidia_key), nvidia_key))

        # Scan all sources in parallel
        scan_tasks = [discCoroutine for _, discCoroutine, _ in sources]
        scan_results = await asyncio.gather(*scan_tasks, return_exceptions=True)

        for i, (source_name, _, api_key) in enumerate(sources):
            discovered = scan_results[i] if not isinstance(scan_results[i], Exception) else []
            results["sources"][source_name] = len(discovered)
            results["scanned"] += len(discovered)

            # Find new models (not in registry)
            new_models = [m for m in discovered if m.model_id not in self.models]
            results["new"] += len(new_models)

            # Validate new models (limit to 5 per source to avoid rate limits)
            validation_tasks = []
            for m in new_models[:5]:
                self.models[m.model_id] = m
                validation_tasks.append(self.validate_model(m, api_key))

            if validation_tasks:
                val_results = await asyncio.gather(*validation_tasks, return_exceptions=True)
                for r in val_results:
                    if r is True:
                        results["validated"] += 1
                    else:
                        results["failed"] += 1

        # Re-validate stale models (older than 24 hours)
        stale = [m for m in self.models.values()
                 if m.is_validated and (time.time() - m.last_validated) > 86400]
        revalidate_tasks = []
        revalidate_keys = []
        for m in stale[:10]:
            env_key = os.getenv(m.api_key_env, "")
            if env_key:
                revalidate_tasks.append(self.validate_model(m, env_key))
                revalidate_keys.append(m.model_id)

        if revalidate_tasks:
            reval_results = await asyncio.gather(*revalidate_tasks, return_exceptions=True)
            for i, r in enumerate(reval_results):
                if r is not True and revalidate_keys[i] in self.models:
                    del self.models[revalidate_keys[i]]

        results["total_in_registry"] = len(self.models)
        self._save_registry()

        return results

    def get_best_free_models(self, intent: str = "general", count: int = 10) -> List[DiscoveredModel]:
        """Get the best validated free models, sorted by speed and quality."""
        validated = [m for m in self.models.values() if m.is_validated]
        # Sort by latency (lower is better), then by tokens_per_sec (higher is better)
        validated.sort(key=lambda m: (m.latency_ms, -m.tokens_per_sec))
        return validated[:count]

    def get_registry_stats(self) -> Dict:
        """Get statistics about the model registry."""
        total = len(self.models)
        validated = sum(1 for m in self.models.values() if m.is_validated)
        by_provider = {}
        for m in self.models.values():
            by_provider.setdefault(m.provider, {"total": 0, "validated": 0})
            by_provider[m.provider]["total"] += 1
            if m.is_validated:
                by_provider[m.provider]["validated"] += 1

        return {
            "total_models": total,
            "validated_models": validated,
            "by_provider": by_provider,
            "last_updated": max((m.last_validated for m in self.models.values()), default=0)
        }


# Singleton
_discovery: Optional[FreeModelDiscovery] = None

def get_discovery() -> FreeModelDiscovery:
    global _discovery
    if _discovery is None:
        _discovery = FreeModelDiscovery()
    return _discovery
