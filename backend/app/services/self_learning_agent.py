from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
from enum import Enum
import time
from datetime import datetime


class ToolCategory(Enum):
    PROMPT_OPTIMIZATION = "prompt_optimization"
    QUALITY_EVALUATION = "quality_evaluation"
    DOCUMENT_PROCESSING = "document_processing"
    VECTOR_SEARCH = "vector_search"
    LLM_ORCHESTRATION = "llm_orchestration"
    SECURITY = "security"
    OBSERVABILITY = "observability"
    CODE_GENERATION = "code_generation"
    MODEL_PROVIDER = "model_provider"


class IntegrationStatus(Enum):
    DISCOVERED = "discovered"
    EVALUATING = "evaluating"
    READY = "ready"
    INTEGRATED = "integrated"
    REJECTED = "rejected"


class ProviderTier(Enum):
    """Free tier classification."""
    TIER_1_TRULY_FREE = "truly_free"  # No credit card, no expiry
    TIER_2_TRIAL_CREDITS = "trial_credits"  # Limited credits
    TIER_3_AGGREGATOR = "aggregator"  # Aggregates multiple providers
    TIER_4_SELF_HOSTED = "self_hosted"  # Open source, run yourself


@dataclass
class ToolInfo:
    """Information about a discovered tool."""
    name: str
    github_url: str
    description: str
    category: ToolCategory
    stars: int
    language: str
    license: str
    last_updated: datetime
    discovered_at: datetime = field(default_factory=datetime.now)
    status: IntegrationStatus = IntegrationStatus.DISCOVERED


@dataclass
class ModelProvider:
    """Information about a free model provider."""
    name: str
    api_base_url: str
    tier: ProviderTier
    models: List[str]
    rate_limit_rpm: int  # Requests per minute
    rate_limit_rpd: int  # Requests per day
    tokens_per_minute: int
    credit_card_required: bool
    notes: str
    signup_url: str
    last_verified: datetime = field(default_factory=datetime.now)
    status: IntegrationStatus = IntegrationStatus.DISCOVERED


@dataclass
class EvaluationResult:
    """Result of tool evaluation."""
    tool: ToolInfo
    quality_score: float
    integration_readiness: float
    license_compatible: bool
    test_results: Dict[str, float]
    recommendations: List[str]
    evaluated_at: datetime = field(default_factory=datetime.now)


class SelfLearningAgent:
    """Continuously discover, evaluate, and integrate new open-source tools and models."""

    # Known high-quality tools for reference
    KNOWN_TOOLS = {
        "prompt_optimization": [
            "stanfordnlp/dspy",
            "microsoft/PromptWizard",
            "jxnl/instructor",
            "dottxt-ai/outlines"
        ],
        "quality_evaluation": [
            "explodinggradients/ragas",
            "google/vera",
            "responsibleai/ASSERT",
            "langfuse/langfuse"
        ],
        "document_processing": [
            "VikParuchuri/marker",
            "bhavnicksm/chonkie",
            "google/langextract"
        ],
        "vector_search": [
            "qdrant/qdrant",
            "Weaviate/weaviate",
            "HaseebKhalid1507/velocirag"
        ],
        "llm_orchestration": [
            "BerriAI/litellm",
            "ollama/ollama",
            "vllm-project/vllm"
        ],
        "security": [
            "microsoft/agent-governance-toolkit",
            "NVIDIA/NeMo-Guardrails",
            "NVIDIA/garak"
        ]
    }

    # ═══════════════════════════════════════════════════════════════════════
    # FREE MODEL PROVIDER REGISTRY - 25+ Providers, 100+ Models
    # ═══════════════════════════════════════════════════════════════════════
    
    FREE_MODEL_PROVIDERS = {
        # ─── TIER 1: TRULY FREE - No Credit Card, No Expiry ──────────────
        "google_ai_studio": ModelProvider(
            name="Google AI Studio",
            api_base_url="https://generativelanguage.googleapis.com/v1beta",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "gemini-2.5-pro",
                "gemini-2.5-flash",
                "gemini-2.5-flash-lite",
                "gemini-2.0-flash",
                "gemini-1.5-pro",
                "gemini-1.5-flash"
            ],
            rate_limit_rpm=15,
            rate_limit_rpd=1500,
            tokens_per_minute=1_000_000,
            credit_card_required=False,
            notes="Most generous free tier. 50 RPD on Pro, 1500 on Flash.",
            signup_url="https://ai.google.dev"
        ),
        "groq": ModelProvider(
            name="Groq",
            api_base_url="https://api.groq.com/openai/v1",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "llama-3.3-70b-versatile",
                "llama-4-scout-17b-16e-instruct",
                "qwen-qwq-32b",
                "qwen3-32b",
                "deepseek-r1-distill-llama-70b",
                "gemma2-9b-it",
                "mixtral-8x7b-32768",
                "meta-llama/llama-4-scout-17b-16e-instruct"
            ],
            rate_limit_rpm=30,
            rate_limit_rpd=14_400,
            tokens_per_minute=6_000,
            credit_card_required=False,
            notes="Fastest inference (300+ tok/s via LPU). Best for speed-critical tasks.",
            signup_url="https://console.groq.com"
        ),
        "openrouter_free": ModelProvider(
            name="OpenRouter Free",
            api_base_url="https://openrouter.ai/api/v1",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "deepseek/deepseek-r1:free",
                "deepseek/deepseek-v3-0324:free",
                "qwen/qwen3-coder-480b:free",
                "meta-llama/llama-4-scout:free",
                "meta-llama/llama-3.3-70b-instruct:free",
                "google/gemma-3-12b-it:free",
                "mistralai/mistral-small-3.1-24b-instruct:free",
                "qwen/qwen-2.5-72b-instruct:free",
                "nvidia/llama-3.1-nemotron-70b-instruct:free"
            ],
            rate_limit_rpm=20,
            rate_limit_rpd=1_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="28+ free models aggregated. Requires $10 credit purchase for 1000 RPD.",
            signup_url="https://openrouter.ai"
        ),
        "mistral": ModelProvider(
            name="Mistral AI",
            api_base_url="https://api.mistral.ai/v1",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "mistral-large-latest",
                "mistral-small-latest",
                "codestral-latest",
                "pixtral-12b-2409",
                "open-mixtral-8x22b",
                "open-mistral-nemo",
                "mistral-embed"
            ],
            rate_limit_rpm=2,
            rate_limit_rpd=1_000_000,  # 1B tokens/month
            tokens_per_minute=1_000_000,
            credit_card_required=False,
            notes="1B tokens/month free. Low RPM but high volume. Excellent for code.",
            signup_url="https://console.mistral.ai"
        ),
        "cerebras": ModelProvider(
            name="Cerebras",
            api_base_url="https://api.cerebras.ai/v1",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "llama-3.3-70b",
                "llama-3.1-8b",
                "qwen-2.5-32b"
            ],
            rate_limit_rpm=30,
            rate_limit_rpd=1_000_000,  # 1M tokens/day
            tokens_per_minute=60_000,
            credit_card_required=False,
            notes="Wafer-scale hardware. Extremely fast inference.",
            signup_url="https://cloud.cerebras.ai"
        ),
        "cloudflare_workers_ai": ModelProvider(
            name="Cloudflare Workers AI",
            api_base_url="https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "@cf/meta/llama-3.1-8b-instruct",
                "@cf/meta/llama-3.2-1b-instruct",
                "@cf/mistral/mistral-7b-instruct-v0.2",
                "@cf/qwen/qwen1.5-14b-chat-awq",
                "@cf/deepseek/deepseek-r1-distill-qwen-32b"
            ],
            rate_limit_rpm=100,
            rate_limit_rpd=10_000,  # 10K neurons/day
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="Edge inference. 10K free neurons/day forever.",
            signup_url="https://dash.cloudflare.com"
        ),
        "huggingface": ModelProvider(
            name="Hugging Face Inference",
            api_base_url="https://api-inference.huggingface.co",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "meta-llama/Meta-Llama-3.1-8B-Instruct",
                "mistralai/Mistral-7B-Instruct-v0.3",
                "Qwen/Qwen2.5-7B-Instruct",
                "google/gemma-2-9b-it",
                "microsoft/Phi-3-mini-4k-instruct",
                "HuggingFaceH4/zephyr-7b-beta",
                "300+ community models"
            ],
            rate_limit_rpm=10,
            rate_limit_rpd=1_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="300+ community models. Serverless inference.",
            signup_url="https://huggingface.co/settings/tokens"
        ),
        "nvidia_nim": ModelProvider(
            name="NVIDIA NIM",
            api_base_url="https://integrate.api.nvidia.com/v1",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "nvidia/llama-3.1-nemotron-70b-instruct",
                "nvidia/llama-3.3-70b-instruct",
                "deepseek-ai/deepseek-r1",
                "meta/llama-3.1-405b-instruct",
                "mistralai/mixtral-8x22b-instruct-v0.1",
                "google/gemma-2-9b-it",
                "microsoft/phi-3-medium-4k-instruct"
            ],
            rate_limit_rpm=40,
            rate_limit_rpd=1_000,  # 1K credits
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="1,000 free credits on signup. Can request up to 5,000.",
            signup_url="https://build.nvidia.com"
        ),
        "sambanova": ModelProvider(
            name="SambaNova",
            api_base_url="https://api.sambanova.ai/v1",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "Meta-Llama-3.3-70B-Instruct",
                "Meta-Llama-3.1-8B-Instruct",
                "DeepSeek-R1-Distill-Llama-70B",
                "Qwen2.5-72B-Instruct"
            ],
            rate_limit_rpm=10,
            rate_limit_rpd=100_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="Free tier + $5 credits. Fast RDU hardware.",
            signup_url="https://cloud.sambanova.ai"
        ),
        "fireworks_ai": ModelProvider(
            name="Fireworks AI",
            api_base_url="https://api.fireworks.ai/inference/v1",
            tier=ProviderTier.TIER_1_TRULY_FREE,
            models=[
                "accounts/fireworks/models/llama-v3p3-70b-instruct",
                "accounts/fireworks/models/deepseek-r1",
                "accounts/fireworks/models/qwen2p5-72b-instruct",
                "accounts/fireworks/models/mixtral-8x22b-instruct"
            ],
            rate_limit_rpm=10,
            rate_limit_rpd=1_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="10 RPM free. 6,000 RPM with payment method.",
            signup_url="https://fireworks.ai"
        ),

        # ─── TIER 2: TRIAL CREDITS ────────────────────────────────────────
        "xai": ModelProvider(
            name="xAI (Grok)",
            api_base_url="https://api.x.ai/v1",
            tier=ProviderTier.TIER_2_TRIAL_CREDITS,
            models=[
                "grok-4",
                "grok-4-fast",
                "grok-3-mini"
            ],
            rate_limit_rpm=20,
            rate_limit_rpd=1_000,
            tokens_per_minute=50_000,
            credit_card_required=False,
            notes="$25 signup credits. 2M token context window on Grok 4.",
            signup_url="https://console.x.ai"
        ),
        "deepseek": ModelProvider(
            name="DeepSeek",
            api_base_url="https://api.deepseek.com/v1",
            tier=ProviderTier.TIER_2_TRIAL_CREDITS,
            models=[
                "deepseek-chat",
                "deepseek-reasoner",
                "deepseek-v3"
            ],
            rate_limit_rpm=20,
            rate_limit_rpd=10_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="5M free tokens on signup. Then $0.14/M input (20-100x cheaper than GPT).",
            signup_url="https://platform.deepseek.com"
        ),
        "openai": ModelProvider(
            name="OpenAI",
            api_base_url="https://api.openai.com/v1",
            tier=ProviderTier.TIER_2_TRIAL_CREDITS,
            models=[
                "gpt-4o-mini",
                "gpt-4o",
                "gpt-4.1-mini",
                "o3-mini"
            ],
            rate_limit_rpm=3,
            rate_limit_rpd=200,
            tokens_per_minute=10_000,
            credit_card_required=True,
            notes="$5 trial credits. Best for hard cases.",
            signup_url="https://platform.openai.com"
        ),
        "anthropic": ModelProvider(
            name="Anthropic (Claude)",
            api_base_url="https://api.anthropic.com/v1",
            tier=ProviderTier.TIER_2_TRIAL_CREDITS,
            models=[
                "claude-sonnet-4-20250514",
                "claude-3-5-haiku-20241022",
                "claude-3-opus-20240229"
            ],
            rate_limit_rpm=5,
            rate_limit_rpd=100,
            tokens_per_minute=10_000,
            credit_card_required=True,
            notes="$5 trial credits. Excellent for analysis and writing.",
            signup_url="https://console.anthropic.com"
        ),
        "together_ai": ModelProvider(
            name="Together AI",
            api_base_url="https://api.together.xyz/v1",
            tier=ProviderTier.TIER_2_TRIAL_CREDITS,
            models=[
                "meta-llama/Meta-Llama-3.3-70B-Instruct-Turbo",
                "meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo",
                "deepseek-ai/DeepSeek-R1",
                "Qwen/Qwen2.5-72B-Instruct-Turbo"
            ],
            rate_limit_rpm=20,
            rate_limit_rpd=1_000,
            tokens_per_minute=10_000,
            credit_card_required=True,
            notes="$5 free credit. 200+ open models.",
            signup_url="https://api.together.ai"
        ),
        "ai21_labs": ModelProvider(
            name="AI21 Labs",
            api_base_url="https://api.ai21.com/studio/v1",
            tier=ProviderTier.TIER_2_TRIAL_CREDITS,
            models=[
                "jamba-1.5-large",
                "jamba-1.5-mini",
                "jamba-instruct"
            ],
            rate_limit_rpm=200,
            rate_limit_rpd=10_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="$10 credits for 3 months. 200 RPM.",
            signup_url="https://www.ai21.com"
        ),

        # ─── TIER 3: AGGREGATORS/GATEWAYS ──────────────────────────────────
        "freetheai": ModelProvider(
            name="FreeTheAi",
            api_base_url="https://freetheai.xyz/v1",
            tier=ProviderTier.TIER_3_AGGREGATOR,
            models=[
                "bbl/*",
                "eve/*",
                "glm/*",
                "kai/*",
                "opc/*",
                "olm/*",
                "60+ models"
            ],
            rate_limit_rpm=60,
            rate_limit_rpd=1_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="60+ free models. OpenAI-compatible. No billing.",
            signup_url="https://freetheai.xyz"
        ),
        "apifreellm": ModelProvider(
            name="ApiFreeLLM",
            api_base_url="https://apifreellm.com/v1",
            tier=ProviderTier.TIER_3_AGGREGATOR,
            models=[
                "200B+ parameter models",
                "Auto-routed"
            ],
            rate_limit_rpm=10,
            rate_limit_rpd=1_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="Unlimited messages. 200B+ models. No token costs.",
            signup_url="https://apifreellm.com"
        ),
        "completions_me": ModelProvider(
            name="Completions.me",
            api_base_url="https://api.completions.me/v1",
            tier=ProviderTier.TIER_3_AGGREGATOR,
            models=[
                "claude-opus-4-6",
                "gpt-5.2",
                "gemini-3.1-pro",
                "15+ premium models"
            ],
            rate_limit_rpm=60,
            rate_limit_rpd=10_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="15+ premium models completely free. No rate limits claimed.",
            signup_url="https://completions.me"
        ),
        "free_ai": ModelProvider(
            name="Free.ai",
            api_base_url="https://api.free.ai/v1",
            tier=ProviderTier.TIER_3_AGGREGATOR,
            models=[
                "qwen-2.5",
                "flux",
                "whisper",
                "kokoro",
                "30K tokens/day"
            ],
            rate_limit_rpm=60,
            rate_limit_rpd=1_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="30K free tokens/day. Self-hosted models at raw cost.",
            signup_url="https://free.ai"
        ),
        "zerolimitai": ModelProvider(
            name="ZeroLimitAI",
            api_base_url="https://api.zerolimitai.com/v1",
            tier=ProviderTier.TIER_3_AGGREGATOR,
            models=[
                "auto (ZeroOptimize routing)",
                "llama-4-scout",
                "deepseek-r1",
                "qwen3-235b",
                "Free models updated daily"
            ],
            rate_limit_rpm=60,
            rate_limit_rpd=2_000,
            tokens_per_minute=10_000,
            credit_card_required=False,
            notes="Auto-routing to best free model daily. $0 free tier.",
            signup_url="https://www.zerolimitai.com"
        ),

        # ─── TIER 4: SELF-HOSTED (Open Source) ─────────────────────────────
        "ollama": ModelProvider(
            name="Ollama",
            api_base_url="http://localhost:11434/v1",
            tier=ProviderTier.TIER_4_SELF_HOSTED,
            models=[
                "llama3.3:70b",
                "llama3.1:8b",
                "qwen2.5:72b",
                "mistral:7b",
                "gemma2:9b",
                "deepseek-r1:70b",
                "codellama:34b",
                "phi3:14b",
                "100+ models"
            ],
            rate_limit_rpm=1000,
            rate_limit_rpd=999_999,
            tokens_per_minute=100_000,
            credit_card_required=False,
            notes="Unlimited local inference. Runs on your hardware.",
            signup_url="https://ollama.com"
        ),
        "lm_studio": ModelProvider(
            name="LM Studio",
            api_base_url="http://localhost:1234/v1",
            tier=ProviderTier.TIER_4_SELF_HOSTED,
            models=[
                "Hugging Face models",
                "GGUF format models",
                "100+ models"
            ],
            rate_limit_rpm=1000,
            rate_limit_rpd=999_999,
            tokens_per_minute=100_000,
            credit_card_required=False,
            notes="Desktop app for local LLM inference. No API limits.",
            signup_url="https://lmstudio.ai"
        ),
        "vllm": ModelProvider(
            name="vLLM",
            api_base_url="http://localhost:8000/v1",
            tier=ProviderTier.TIER_4_SELF_HOSTED,
            models=[
                "Any HuggingFace model",
                "PagedAttention for efficiency",
                "OpenAI-compatible API"
            ],
            rate_limit_rpm=1000,
            rate_limit_rpd=999_999,
            tokens_per_minute=100_000,
            credit_card_required=False,
            notes="High-throughput serving. 2-24x faster than HuggingFace.",
            signup_url="https://github.com/vllm-project/vllm"
        ),
        "llama_cpp": ModelProvider(
            name="llama.cpp",
            api_base_url="http://localhost:8080/v1",
            tier=ProviderTier.TIER_4_SELF_HOSTED,
            models=[
                "GGUF format models",
                "Quantized models (Q4, Q5, Q8)",
                "Runs on CPU/GPU"
            ],
            rate_limit_rpm=1000,
            rate_limit_rpd=999_999,
            tokens_per_minute=50_000,
            credit_card_required=False,
            notes="C++ inference. Runs on MacBook, edge devices.",
            signup_url="https://github.com/ggerganov/llama.cpp"
        )
    }

    def __init__(self):
        self.discovered_tools: Dict[str, ToolInfo] = {}
        self.discovered_providers: Dict[str, ModelProvider] = {}
        self.evaluation_results: Dict[str, EvaluationResult] = {}
        self.integration_registry: Dict[str, dict] = {}
        
        # Initialize with known providers
        for name, provider in self.FREE_MODEL_PROVIDERS.items():
            self.discovered_providers[name] = provider

    async def discover_tools(
        self,
        categories: Optional[List[ToolCategory]] = None
    ) -> List[ToolInfo]:
        """Discover new tools from various sources."""
        
        discovered = []
        
        # Simulate discovery from different sources
        new_tools = await self._discover_from_github(categories)
        discovered.extend(new_tools)
        
        new_tools = await self._discover_from_papers_with_code()
        discovered.extend(new_tools)
        
        new_tools = await self._discover_from_huggingface()
        discovered.extend(new_tools)
        
        # Store discovered tools
        for tool in discovered:
            self.discovered_tools[tool.github_url] = tool
        
        return discovered

    # ═══════════════════════════════════════════════════════════════════════
    # MODEL DISCOVERY - Part of Self-Learning Agent
    # ═══════════════════════════════════════════════════════════════════════
    
    async def discover_model_providers(self) -> List[ModelProvider]:
        """Discover new free model providers from multiple sources."""
        
        discovered = []
        
        # 1. Check for new providers from GitHub trending
        new_providers = await self._discover_providers_from_github()
        discovered.extend(new_providers)
        
        # 2. Check for new providers from API directories
        new_providers = await self._discover_providers_from_directories()
        discovered.extend(new_providers)
        
        # 3. Check for new self-hosted options
        new_providers = await self._discover_self_hosted_options()
        discovered.extend(new_providers)
        
        # Store discovered providers
        for provider in discovered:
            if provider.api_base_url not in self.discovered_providers:
                self.discovered_providers[provider.name] = provider
        
        return discovered

    async def _discover_providers_from_github(self) -> List[ModelProvider]:
        """Discover new providers from GitHub trending AI repositories."""
        
        # In production, would query GitHub API for trending AI repos
        # that expose free API endpoints
        
        new_providers = [
            ModelProvider(
                name="New GitHub Provider",
                api_base_url="https://api.example.com/v1",
                tier=ProviderTier.TIER_1_TRULY_FREE,
                models=["discovered-model"],
                rate_limit_rpm=10,
                rate_limit_rpd=1000,
                tokens_per_minute=10000,
                credit_card_required=False,
                notes="Discovered from GitHub trending",
                signup_url="https://github.com/example"
            )
        ]
        
        return new_providers

    async def _discover_providers_from_directories(self) -> List[ModelProvider]:
        """Discover new providers from API directories and aggregators."""
        
        # Check OpenRouter for new free models
        # Check Hugging Face for new free inference endpoints
        # Check Papers with Code for new model releases
        
        return []

    async def _discover_self_hosted_options(self) -> List[ModelProvider]:
        """Discover new self-hosted inference options."""
        
        # Check for new open-source inference engines
        # Check for new quantized models
        # Check for new deployment tools
        
        return []

    def get_free_providers_by_tier(self) -> Dict[ProviderTier, List[ModelProvider]]:
        """Get all free providers organized by tier."""
        
        tiered = {tier: [] for tier in ProviderTier}
        
        for provider in self.discovered_providers.values():
            tiered[provider.tier].append(provider)
        
        return tiered

    def get_best_free_providers(
        self,
        use_case: str = "general",
        max_rpm: int = 0,
        require_no_card: bool = True
    ) -> List[ModelProvider]:
        """Get best free providers for a specific use case."""
        
        candidates = []
        
        for provider in self.discovered_providers.values():
            # Filter by credit card requirement
            if require_no_card and provider.credit_card_required:
                continue
            
            # Filter by rate limit
            if max_rpm > 0 and provider.rate_limit_rpm < max_rpm:
                continue
            
            # Score provider for use case
            score = self._score_provider_for_use_case(provider, use_case)
            candidates.append((provider, score))
        
        # Sort by score descending
        candidates.sort(key=lambda x: x[1], reverse=True)
        
        return [p[0] for p in candidates]

    def _score_provider_for_use_case(
        self,
        provider: ModelProvider,
        use_case: str
    ) -> float:
        """Score provider for a specific use case."""
        
        score = 0.0
        
        # Tier bonus
        tier_bonus = {
            ProviderTier.TIER_1_TRULY_FREE: 0.4,
            ProviderTier.TIER_3_AGGREGATOR: 0.3,
            ProviderTier.TIER_4_SELF_HOSTED: 0.2,
            ProviderTier.TIER_2_TRIAL_CREDITS: 0.1
        }
        score += tier_bonus.get(provider.tier, 0)
        
        # Rate limit bonus
        if provider.rate_limit_rpm >= 30:
            score += 0.2
        elif provider.rate_limit_rpm >= 10:
            score += 0.1
        
        # Token limit bonus
        if provider.tokens_per_minute >= 100_000:
            score += 0.2
        elif provider.tokens_per_minute >= 10_000:
            score += 0.1
        
        # Model count bonus
        if len(provider.models) >= 5:
            score += 0.1
        
        # Use case specific bonuses
        if use_case == "coding":
            coding_providers = ["groq", "mistral", "cerebras", "nvidia_nim"]
            if provider.name.lower() in coding_providers:
                score += 0.2
        elif use_case == "speed":
            speed_providers = ["groq", "cerebras", "cloudflare_workers_ai"]
            if provider.name.lower() in speed_providers:
                score += 0.3
        elif use_case == "quality":
            quality_providers = ["google_ai_studio", "xai", "openai", "anthropic"]
            if provider.name.lower() in quality_providers:
                score += 0.3
        elif use_case == "unlimited":
            if provider.tier == ProviderTier.TIER_4_SELF_HOSTED:
                score += 0.4
        
        return score

    def get_provider_status_summary(self) -> dict:
        """Get summary of all discovered providers."""
        
        summary = {
            "total_providers": len(self.discovered_providers),
            "total_models": sum(len(p.models) for p in self.discovered_providers.values()),
            "by_tier": {
                tier.value: len([
                    p for p in self.discovered_providers.values()
                    if p.tier == tier
                ])
                for tier in ProviderTier
            },
            "no_card_required": len([
                p for p in self.discovered_providers.values()
                if not p.credit_card_required
            ]),
            "providers": {
                name: {
                    "tier": p.tier.value,
                    "models": len(p.models),
                    "rpm": p.rate_limit_rpm,
                    "rpd": p.rate_limit_rpd,
                    "card_required": p.credit_card_required
                }
                for name, p in self.discovered_providers.items()
            }
        }
        
        return summary

    async def _discover_from_github(
        self,
        categories: Optional[List[ToolCategory]] = None
    ) -> List[ToolInfo]:
        """Discover tools from GitHub trending."""
        
        # Simulated GitHub discovery
        # In production, would use GitHub API
        
        trending_tools = [
            ToolInfo(
                name="VelociRAG",
                github_url="HaseebKhalid1507/velocirag",
                description="Lightning-fast RAG with 4-layer fusion",
                category=ToolCategory.VECTOR_SEARCH,
                stars=1500,
                language="Python",
                license="MIT",
                last_updated=datetime.now()
            ),
            ToolInfo(
                name="LangExtract",
                github_url="google/langextract",
                description="Structured extraction from unstructured text",
                category=ToolCategory.DOCUMENT_PROCESSING,
                stars=5000,
                language="Python",
                license="Apache-2.0",
                last_updated=datetime.now()
            ),
            ToolInfo(
                name="OpenLIT",
                github_url="openlit/openlit",
                description="OpenTelemetry-native AI observability",
                category=ToolCategory.OBSERVABILITY,
                stars=3000,
                language="Python",
                license="Apache-2.0",
                last_updated=datetime.now()
            ),
            ToolInfo(
                name="Adrian",
                github_url="secureagentics/Adrian",
                description="Runtime agent security protection",
                category=ToolCategory.SECURITY,
                stars=800,
                language="Python",
                license="MIT",
                last_updated=datetime.now()
            )
        ]
        
        # Filter by categories if specified
        if categories:
            trending_tools = [
                t for t in trending_tools 
                if t.category in categories
            ]
        
        return trending_tools

    async def _discover_from_papers_with_code(self) -> List[ToolInfo]:
        """Discover tools from Papers with Code."""
        
        # Simulated Papers with Code discovery
        paper_tools = [
            ToolInfo(
                name="Vera",
                github_url="google/vera",
                description="Hybrid AI evaluation engine",
                category=ToolCategory.QUALITY_EVALUATION,
                stars=2000,
                language="Python",
                license="Apache-2.0",
                last_updated=datetime.now()
            ),
            ToolInfo(
                name="PromptWizard",
                github_url="microsoft/PromptWizard",
                description="Task-aware self-evolving prompt optimization",
                category=ToolCategory.PROMPT_OPTIMIZATION,
                stars=1500,
                language="Python",
                license="MIT",
                last_updated=datetime.now()
            )
        ]
        
        return paper_tools

    async def _discover_from_huggingface(self) -> List[ToolInfo]:
        """Discover tools from Hugging Face."""
        
        # Simulated Hugging Face discovery
        hf_tools = [
            ToolInfo(
                name="SmolAgents",
                github_url="huggingface/smolagents",
                description="Minimalist framework for AI agents",
                category=ToolCategory.LLM_ORCHESTRATION,
                stars=10000,
                language="Python",
                license="Apache-2.0",
                last_updated=datetime.now()
            )
        ]
        
        return hf_tools

    async def evaluate_tool(self, tool: ToolInfo) -> EvaluationResult:
        """Evaluate a discovered tool for integration readiness."""
        
        # 1. Check license compatibility
        license_compatible = self._check_license(tool.license)
        
        # 2. Run quality tests
        test_results = await self._run_quality_tests(tool)
        
        # 3. Calculate quality score
        quality_score = self._calculate_quality_score(tool, test_results)
        
        # 4. Calculate integration readiness
        integration_readiness = self._calculate_integration_readiness(
            tool, test_results, license_compatible
        )
        
        # 5. Generate recommendations
        recommendations = self._generate_recommendations(
            tool, test_results, license_compatible
        )
        
        result = EvaluationResult(
            tool=tool,
            quality_score=quality_score,
            integration_readiness=integration_readiness,
            license_compatible=license_compatible,
            test_results=test_results,
            recommendations=recommendations
        )
        
        # Store result
        self.evaluation_results[tool.github_url] = result
        
        # Update tool status
        if integration_readiness >= 0.7 and license_compatible:
            tool.status = IntegrationStatus.READY
        else:
            tool.status = IntegrationStatus.REJECTED
        
        return result

    def _check_license(self, license: str) -> bool:
        """Check if license is compatible with our project."""
        
        compatible_licenses = [
            "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause",
            "ISC", "MPL-2.0", "LGPL-3.0", "GPL-3.0"
        ]
        
        # GPL-3.0 requires derivative works to be GPL
        # We'll accept it but note the restriction
        
        return license in compatible_licenses

    async def _run_quality_tests(self, tool: ToolInfo) -> Dict[str, float]:
        """Run automated quality tests on a tool."""
        
        # Simulated test results
        # In production, would actually run tests
        
        test_results = {
            "installation": 0.9,
            "documentation": 0.7,
            "test_coverage": 0.6,
            "code_quality": 0.8,
            "performance": 0.7
        }
        
        # Adjust based on tool characteristics
        if tool.stars > 5000:
            test_results["community"] = 0.9
        elif tool.stars > 1000:
            test_results["community"] = 0.7
        else:
            test_results["community"] = 0.5
        
        return test_results

    def _calculate_quality_score(
        self,
        tool: ToolInfo,
        test_results: Dict[str, float]
    ) -> float:
        """Calculate overall quality score."""
        
        # Weighted average of test results
        weights = {
            "installation": 0.15,
            "documentation": 0.20,
            "test_coverage": 0.20,
            "code_quality": 0.20,
            "performance": 0.15,
            "community": 0.10
        }
        
        weighted_sum = sum(
            test_results.get(metric, 0) * weight
            for metric, weight in weights.items()
        )
        
        return weighted_sum

    def _calculate_integration_readiness(
        self,
        tool: ToolInfo,
        test_results: Dict[str, float],
        license_compatible: bool
    ) -> float:
        """Calculate integration readiness score."""
        
        if not license_compatible:
            return 0.0
        
        # Base score from quality tests
        base_score = self._calculate_quality_score(tool, test_results)
        
        # Bonus for well-maintained tools
        maintenance_bonus = 0.0
        if tool.stars > 5000:
            maintenance_bonus = 0.1
        elif tool.stars > 1000:
            maintenance_bonus = 0.05
        
        # Bonus for Python (our primary language)
        language_bonus = 0.05 if tool.language == "Python" else 0.0
        
        final_score = base_score + maintenance_bonus + language_bonus
        
        return min(final_score, 1.0)

    def _generate_recommendations(
        self,
        tool: ToolInfo,
        test_results: Dict[str, float],
        license_compatible: bool
    ) -> List[str]:
        """Generate integration recommendations."""
        
        recommendations = []
        
        if not license_compatible:
            recommendations.append(
                f"License {tool.license} may have restrictions. Review before integration."
            )
        
        if test_results.get("documentation", 0) < 0.7:
            recommendations.append(
                "Improve documentation before integration"
            )
        
        if test_results.get("test_coverage", 0) < 0.7:
            recommendations.append(
                "Increase test coverage for reliability"
            )
        
        if tool.stars < 500:
            recommendations.append(
                "Low community adoption. Consider waiting for more maturity."
            )
        
        if not recommendations:
            recommendations.append("Ready for integration")
        
        return recommendations

    async def integrate_tool(
        self,
        tool: ToolInfo,
        evaluation: EvaluationResult
    ) -> bool:
        """Integrate a validated tool into the system."""
        
        # Check if ready for integration
        if tool.status != IntegrationStatus.READY:
            return False
        
        if evaluation.integration_readiness < 0.7:
            return False
        
        # Create integration record
        integration_record = {
            "tool": tool.name,
            "github_url": tool.github_url,
            "category": tool.category.value,
            "quality_score": evaluation.quality_score,
            "integrated_at": datetime.now().isoformat(),
            "status": "active"
        }
        
        # Store in registry
        self.integration_registry[tool.github_url] = integration_record
        
        # Update tool status
        tool.status = IntegrationStatus.INTEGRATED
        
        return True

    def get_integration_status(self) -> Dict[str, dict]:
        """Get status of all integrated tools."""
        
        return {
            "discovered": len([
                t for t in self.discovered_tools.values()
                if t.status == IntegrationStatus.DISCOVERED
            ]),
            "evaluating": len([
                t for t in self.discovered_tools.values()
                if t.status == IntegrationStatus.EVALUATING
            ]),
            "ready": len([
                t for t in self.discovered_tools.values()
                if t.status == IntegrationStatus.READY
            ]),
            "integrated": len(self.integration_registry),
            "rejected": len([
                t for t in self.discovered_tools.values()
                if t.status == IntegrationStatus.REJECTED
            ]),
            "tools": {
                url: {
                    "name": info.name,
                    "category": info.category.value,
                    "status": info.status.value,
                    "stars": info.stars
                }
                for url, info in self.discovered_tools.items()
            }
        }
