from typing import Any, List, Dict
from dataclasses import dataclass

from app.services.query_classifier import QueryClassification, Complexity, Intent


@dataclass
class ProviderOption:
    """Provider configuration."""
    name: str
    cost_per_1k_tokens: float
    quality_score: float
    latency_factor: float
    credits_per_month: float
    rate_limit_per_min: int
    best_for: List[str]


class ProviderSelector:
    """Select optimal free-tier providers based on query characteristics."""

    PROVIDERS = {
        # Tier 1: Truly Free
        "google_vertex_adc": ProviderOption(
            name="google_vertex_adc",
            cost_per_1k_tokens=0.0,
            quality_score=0.90,
            latency_factor=1.4,
            credits_per_month=float('inf'),
            rate_limit_per_min=10,
            best_for=["analysis", "writing"]
        ),
        "google_ai_studio": ProviderOption(
            name="google_ai_studio",
            cost_per_1k_tokens=0.0,
            quality_score=0.87,
            latency_factor=0.8,
            credits_per_month=float('inf'),
            rate_limit_per_min=60,
            best_for=["multimodal", "fast", "general", "multilingual"]
        ),
        "google_ai_pro": ProviderOption(
            name="google_ai_pro",
            cost_per_1k_tokens=0.0,
            quality_score=0.90,
            latency_factor=1.5,
            credits_per_month=float('inf'),
            rate_limit_per_min=5,
            best_for=["analysis", "writing"]
        ),
        "groq": ProviderOption(
            name="groq",
            cost_per_1k_tokens=0.0,
            quality_score=0.88,
            latency_factor=0.5,
            credits_per_month=float('inf'),
            rate_limit_per_min=30,
            best_for=["fast_inference", "chat", "general", "coding"]
        ),
        "openrouter_free": ProviderOption(
            name="openrouter_free",
            cost_per_1k_tokens=0.0,
            quality_score=0.90,
            latency_factor=1.5,
            credits_per_month=float('inf'),
            rate_limit_per_min=10,
            best_for=["balanced", "general", "quality"]
        ),
        "mistral": ProviderOption(
            name="mistral",
            cost_per_1k_tokens=0.0,
            quality_score=0.89,
            latency_factor=0.9,
            credits_per_month=float('inf'),
            rate_limit_per_min=30,
            best_for=["coding", "analysis", "general", "multilingual"]
        ),
        "cerebras": ProviderOption(
            name="cerebras",
            cost_per_1k_tokens=0.0,
            quality_score=0.85,
            latency_factor=0.6,
            credits_per_month=float('inf'),
            rate_limit_per_min=30,
            best_for=["speed", "fast_inference", "chat"]
        ),
        "cloudflare_workers_ai": ProviderOption(
            name="cloudflare_workers_ai",
            cost_per_1k_tokens=0.0,
            quality_score=0.75,
            latency_factor=0.7,
            credits_per_month=float('inf'),
            rate_limit_per_min=30,
            best_for=["speed", "edge", "fast_inference"]
        ),
        "huggingface": ProviderOption(
            name="huggingface",
            cost_per_1k_tokens=0.0,
            quality_score=0.85,
            latency_factor=1.2,
            credits_per_month=float('inf'),
            rate_limit_per_min=10,
            best_for=["open_source", "research", "general"]
        ),
        "nvidia_nim": ProviderOption(
            name="nvidia_nim",
            cost_per_1k_tokens=0.0,
            quality_score=0.92,
            latency_factor=1.3,
            credits_per_month=1000,
            rate_limit_per_min=5,
            best_for=["complex_reasoning", "code", "analysis", "quality"]
        ),
        "sambanova": ProviderOption(
            name="sambanova",
            cost_per_1k_tokens=0.0,
            quality_score=0.88,
            latency_factor=2.0,
            credits_per_month=float('inf'),
            rate_limit_per_min=10,
            best_for=["quality", "general"]
        ),
        # Tier 2: Trial / Credits
        "fireworks_ai": ProviderOption(
            name="fireworks_ai",
            cost_per_1k_tokens=0.0002,
            quality_score=0.88,
            latency_factor=0.8,
            credits_per_month=5.0,
            rate_limit_per_min=20,
            best_for=["fast_inference", "coding", "general"]
        ),
        "xai": ProviderOption(
            name="xai",
            cost_per_1k_tokens=0.001,
            quality_score=0.91,
            latency_factor=0.9,
            credits_per_month=25.0,
            rate_limit_per_min=10,
            best_for=["quality", "reasoning", "creative"]
        ),
        # Tier 3: Paid
        "openai": ProviderOption(
            name="openai",
            cost_per_1k_tokens=0.00015,
            quality_score=0.93,
            latency_factor=1.0,
            credits_per_month=5.0,
            rate_limit_per_min=3,
            best_for=["general", "creative", "quality", "coding"]
        ),
        "anthropic": ProviderOption(
            name="anthropic",
            cost_per_1k_tokens=0.003,
            quality_score=0.95,
            latency_factor=1.1,
            credits_per_month=5.0,
            rate_limit_per_min=3,
            best_for=["quality", "creative", "analysis", "reasoning"]
        ),
        "deepseek": ProviderOption(
            name="deepseek",
            cost_per_1k_tokens=0.00014,
            quality_score=0.90,
            latency_factor=1.2,
            credits_per_month=float('inf'),
            rate_limit_per_min=10,
            best_for=["coding", "analysis", "budget"]
        ),
        "together_ai": ProviderOption(
            name="together_ai",
            cost_per_1k_tokens=0.0006,
            quality_score=0.90,
            latency_factor=1.0,
            credits_per_month=5.0,
            rate_limit_per_min=20,
            best_for=["balanced", "general", "writing"]
        ),
        "ai21_labs": ProviderOption(
            name="ai21_labs",
            cost_per_1k_tokens=0.001,
            quality_score=0.87,
            latency_factor=1.2,
            credits_per_month=float('inf'),
            rate_limit_per_min=10,
            best_for=["writing", "analysis"]
        ),
        # Tier 4: Free (limited)
        "freetheai": ProviderOption(
            name="freetheai",
            cost_per_1k_tokens=0.0,
            quality_score=0.60,
            latency_factor=2.5,
            credits_per_month=float('inf'),
            rate_limit_per_min=5,
            best_for=["budget"]
        ),
        "zerolimitai": ProviderOption(
            name="zerolimitai",
            cost_per_1k_tokens=0.0,
            quality_score=0.60,
            latency_factor=2.5,
            credits_per_month=float('inf'),
            rate_limit_per_min=5,
            best_for=["budget"]
        ),
        # Tier 5: Self-Hosted
        "ollama": ProviderOption(
            name="ollama",
            cost_per_1k_tokens=0.0,
            quality_score=0.80,
            latency_factor=1.5,
            credits_per_month=float('inf'),
            rate_limit_per_min=60,
            best_for=["unlimited", "privacy", "general"]
        ),
    }

    def select_provider(
        self,
        classification: QueryClassification
    ) -> str:
        """Select the single best provider for a query."""

        providers = self.select_providers(classification, max_providers=1)
        return providers[0] if providers else "groq"

    def select_providers(
        self,
        classification: QueryClassification,
        max_providers: int = 3
    ) -> List[str]:
        """Select multiple providers for synthesis."""

        scored_providers = []

        for name, provider in self.PROVIDERS.items():
            score = self._score_provider(provider, classification)
            scored_providers.append((name, score))

        scored_providers.sort(key=lambda x: x[1], reverse=True)

        return [p[0] for p in scored_providers[:max_providers]]

    def _score_provider(
        self,
        provider: ProviderOption,
        classification: QueryClassification
    ) -> float:
        """Score provider for given query characteristics."""

        score = 0.0

        domain = classification.domain.value
        if domain in provider.best_for:
            score += 0.3

        if classification.complexity == Complexity.COMPLEX:
            score += provider.quality_score * 0.4
        elif classification.complexity == Complexity.MEDIUM:
            score += (provider.quality_score * 0.3) + ((1 - provider.latency_factor) * 0.1)
        else:
            score += (1 - provider.latency_factor) * 0.3

        if provider.cost_per_1k_tokens == 0:
            score += 0.2

        if provider.rate_limit_per_min >= 20:
            score += 0.1
        elif provider.rate_limit_per_min >= 10:
            score += 0.05

        return score

    def get_provider_info(self, name: str) -> ProviderOption:
        """Get provider information."""
        return self.PROVIDERS.get(name)

    def classify_complexity_tier(
        self,
        query: str,
        classification: QueryClassification
    ) -> str:
        """Return 'COMPLEX' for deep coding/architecture/analysis or 'SIMPLE' for fast chat."""
        lower = (query or "").lower()
        arch_keywords = (
            "architecture", "architect", "design", "refactor", "system",
            "microservice", "algorithm", "rtl", "verilog", "systemverilog",
            "debug", "optimize", "implement", "pipeline", "concurrency",
            "testbench", "verification", "agent", "multi-file",
        )
        if classification.complexity == Complexity.COMPLEX:
            return "COMPLEX"
        if classification.intent == Intent.CODING:
            return "COMPLEX"
        if any(kw in lower for kw in arch_keywords):
            return "COMPLEX"
        if classification.complexity == Complexity.MEDIUM and classification.intent == Intent.ANALYSIS:
            return "COMPLEX"
        return "SIMPLE"

    def get_routing_plan(
        self,
        query: str,
        classification: QueryClassification,
        max_providers: int = 8
    ) -> Dict[str, Any]:
        """Return complexity-aware provider order and per-provider model hints."""
        tier = self.classify_complexity_tier(query, classification)
        scored = self.select_providers(classification, max_providers=len(self.PROVIDERS))

        if tier == "COMPLEX":
            tier_priority = [
                "google_vertex_adc",
                "google_ai_pro",
                "nvidia_nim",
                "openrouter_free",
                "google_ai_studio",
                "groq",
                "ollama",
            ]
            model_hints: Dict[str, str] = {
                "google_vertex_adc": "gemini-2.5-pro",
                "google_ai_pro": "gemini-2.5-pro",
                "nvidia_nim": "nvidia/nemotron-3-ultra-550b-a55b",
                "openrouter_free": "nvidia/nemotron-3-ultra-550b-a55b:free",
                "google_ai_studio": "gemini-3.1-flash-lite",
                "groq": "openai/gpt-oss-120b",
                "ollama": "qwen2.5:32b",
            }
        else:
            tier_priority = ["groq", "google_ai_studio", "openrouter_free", "nvidia_nim", "ollama"]
            model_hints = {
                "groq": "openai/gpt-oss-120b",
                "google_ai_studio": "gemini-3.1-flash-lite",
                "openrouter_free": "nvidia/nemotron-3-ultra-550b-a55b:free",
                "nvidia_nim": "nvidia/nemotron-3-ultra-550b-a55b",
                "ollama": "qwen2.5:14b",
            }

        ordered: List[str] = []
        for p in tier_priority + scored:
            if p not in ordered:
                ordered.append(p)

        return {
            "complexity_tier": tier,
            "providers": ordered[:max_providers],
            "model_hints": model_hints,
        }
