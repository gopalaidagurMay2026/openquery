"""Automated Free-Tier Key Watchdog and Strict $0 Spend Lock across all 19 providers."""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

import httpx

from app.services.fallback import classify_exception, get_circuit_breaker
from app.services.providers import (
    PROVIDER_REGISTRY,
    get_provider,
    is_demo_response,
    resolve_provider_name,
)

DEFAULT_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
SPEND_LOCK_COOLDOWN_SECONDS = 86_400.0


class KeyStatus(str, Enum):
    ACTIVE_FREE = "ACTIVE_FREE"
    RATE_LIMITED_TEMP = "RATE_LIMITED_TEMP"
    EXPIRED_OR_PAID_ONLY = "EXPIRED_OR_PAID_ONLY"
    INVALID_KEY = "INVALID_KEY"
    UNCONFIGURED = "UNCONFIGURED"


PROVIDER_META: Dict[str, Dict[str, Any]] = {
    "google_vertex_adc": {
        "display_name": "Google Vertex AI (ADC)",
        "env_var": "",
        "secondary_env_var": "",
        "auth_type": "adc",
        "project_id": os.getenv("GOOGLE_CLOUD_PROJECT", "project-8ebc3708-403c-4547-914"),
        "signup_url": "https://console.cloud.google.com/vertex-ai?project=project-8ebc3708-403c-4547-914",
        "console_url": "https://console.cloud.google.com/vertex-ai?project=project-8ebc3708-403c-4547-914",
        "billing_unsubscribe_url": "https://console.cloud.google.com/billing?project=project-8ebc3708-403c-4547-914",
        "is_paid_only_by_default": False,
    },
    "google_ai_studio": {
        "display_name": "Google AI Studio",
        "env_var": "GOOGLE_AI_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://aistudio.google.com/app/apikey",
        "billing_unsubscribe_url": "https://console.cloud.google.com/billing",
        "is_paid_only_by_default": False,
    },
    "google_ai_pro": {
        "display_name": "Google AI Studio (Gemini Pro)",
        "env_var": "GOOGLE_AI_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://aistudio.google.com/app/apikey",
        "billing_unsubscribe_url": "https://console.cloud.google.com/billing",
        "is_paid_only_by_default": False,
    },
    "groq": {
        "display_name": "Groq",
        "env_var": "GROQ_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://console.groq.com/keys",
        "billing_unsubscribe_url": "https://console.groq.com/settings/billing",
        "is_paid_only_by_default": False,
    },
    "openrouter_free": {
        "display_name": "OpenRouter Free",
        "env_var": "OPENROUTER_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://openrouter.ai/settings/keys",
        "billing_unsubscribe_url": "https://openrouter.ai/settings/credits",
        "is_paid_only_by_default": False,
    },
    "mistral": {
        "display_name": "Mistral AI",
        "env_var": "MISTRAL_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://console.mistral.ai/api-keys",
        "billing_unsubscribe_url": "https://console.mistral.ai/billing",
        "is_paid_only_by_default": False,
    },
    "cerebras": {
        "display_name": "Cerebras",
        "env_var": "CEREBRAS_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://cloud.cerebras.ai/",
        "billing_unsubscribe_url": "https://cloud.cerebras.ai/billing",
        "is_paid_only_by_default": False,
    },
    "cloudflare_workers_ai": {
        "display_name": "Cloudflare Workers AI",
        "env_var": "CLOUDFLARE_API_KEY",
        "secondary_env_var": "CLOUDFLARE_ACCOUNT_ID",
        "signup_url": "https://dash.cloudflare.com/?to=/:account/ai/workers-ai",
        "billing_unsubscribe_url": "https://dash.cloudflare.com/?to=/:account/billing",
        "is_paid_only_by_default": False,
    },
    "huggingface": {
        "display_name": "Hugging Face",
        "env_var": "HUGGINGFACE_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://huggingface.co/settings/tokens",
        "billing_unsubscribe_url": "https://huggingface.co/settings/billing",
        "is_paid_only_by_default": False,
    },
    "nvidia_nim": {
        "display_name": "NVIDIA NIM",
        "env_var": "NVIDIA_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://build.nvidia.com/explore/discover",
        "billing_unsubscribe_url": "https://org.ngc.nvidia.com/billing",
        "is_paid_only_by_default": False,
    },
    "sambanova": {
        "display_name": "SambaNova",
        "env_var": "SAMBANOVA_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://cloud.sambanova.ai/apis",
        "billing_unsubscribe_url": "https://cloud.sambanova.ai/billing",
        "is_paid_only_by_default": False,
    },
    "fireworks_ai": {
        "display_name": "Fireworks AI",
        "env_var": "FIREWORKS_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://fireworks.ai/account/api-keys",
        "billing_unsubscribe_url": "https://fireworks.ai/account/billing",
        "is_paid_only_by_default": False,
    },
    "xai": {
        "display_name": "xAI (Grok)",
        "env_var": "XAI_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://console.x.ai/",
        "billing_unsubscribe_url": "https://console.x.ai/team/billing",
        "is_paid_only_by_default": True,
    },
    "deepseek": {
        "display_name": "DeepSeek",
        "env_var": "DEEPSEEK_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://platform.deepseek.com/api_keys",
        "billing_unsubscribe_url": "https://platform.deepseek.com/top_up",
        "is_paid_only_by_default": False,
    },
    "openai": {
        "display_name": "OpenAI",
        "env_var": "OPENAI_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://platform.openai.com/api-keys",
        "billing_unsubscribe_url": "https://platform.openai.com/settings/organization/billing/overview",
        "is_paid_only_by_default": True,
    },
    "anthropic": {
        "display_name": "Anthropic",
        "env_var": "ANTHROPIC_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://console.anthropic.com/settings/keys",
        "billing_unsubscribe_url": "https://console.anthropic.com/settings/billing",
        "is_paid_only_by_default": True,
    },
    "together_ai": {
        "display_name": "Together AI",
        "env_var": "TOGETHER_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://api.together.xyz/settings/api-keys",
        "billing_unsubscribe_url": "https://api.together.xyz/settings/billing",
        "is_paid_only_by_default": False,
    },
    "ai21_labs": {
        "display_name": "AI21 Labs",
        "env_var": "AI21_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://studio.ai21.com/account/api-key",
        "billing_unsubscribe_url": "https://studio.ai21.com/account/billing",
        "is_paid_only_by_default": True,
    },
    "freetheai": {
        "display_name": "FreeTheAI",
        "env_var": "FREETHEAI_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://freetheai.com/",
        "billing_unsubscribe_url": "https://freetheai.com/billing",
        "is_paid_only_by_default": False,
    },
    "zerolimitai": {
        "display_name": "ZeroLimitAI",
        "env_var": "ZEROLIMITAI_API_KEY",
        "secondary_env_var": "",
        "signup_url": "https://zerolimitai.com/",
        "billing_unsubscribe_url": "https://zerolimitai.com/billing",
        "is_paid_only_by_default": False,
    },
    "ollama": {
        "display_name": "Local Ollama (RTX 5090)",
        "env_var": "",
        "secondary_env_var": "",
        "signup_url": "http://localhost:11434/api/tags",
        "billing_unsubscribe_url": "",
        "is_paid_only_by_default": False,
    },
}


PROVIDER_QUOTA_BASELINES: Dict[str, Dict[str, Any]] = {
    "google_vertex_adc": {"tokens_limit": 150_000, "requests_limit": 50, "unit": "tok"},
    "google_ai_studio": {"tokens_limit": 1_000_000, "requests_limit": 1_500, "unit": "req"},
    "google_ai_pro": {"tokens_limit": 250_000, "requests_limit": 100, "unit": "req"},
    "groq": {"tokens_limit": 500_000, "requests_limit": 14_400, "unit": "tok"},
    "openrouter_free": {"tokens_limit": None, "requests_limit": 200, "unit": "req"},
    "nvidia_nim": {"tokens_limit": None, "requests_limit": 1_000, "unit": "credits"},
    "mistral": {"tokens_limit": 500_000, "requests_limit": 1_000, "unit": "tok"},
    "cerebras": {"tokens_limit": 1_000_000, "requests_limit": 14_400, "unit": "tok"},
    "cloudflare_workers_ai": {"tokens_limit": None, "requests_limit": 10_000, "unit": "neurons"},
    "huggingface": {"tokens_limit": None, "requests_limit": 1_000, "unit": "req"},
    "sambanova": {"tokens_limit": None, "requests_limit": 1_000, "unit": "req"},
    "fireworks_ai": {"tokens_limit": None, "requests_limit": 1_000, "unit": "req"},
    "xai": {"tokens_limit": None, "requests_limit": 1_000, "unit": "req"},
    "deepseek": {"tokens_limit": 5_000_000, "requests_limit": 10_000, "unit": "tok"},
    "openai": {"tokens_limit": None, "requests_limit": 200, "unit": "req"},
    "anthropic": {"tokens_limit": None, "requests_limit": 100, "unit": "req"},
    "together_ai": {"tokens_limit": None, "requests_limit": 1_000, "unit": "req"},
    "ai21_labs": {"tokens_limit": None, "requests_limit": 500, "unit": "req"},
    "freetheai": {"tokens_limit": None, "requests_limit": 200, "unit": "req"},
    "zerolimitai": {"tokens_limit": None, "requests_limit": 200, "unit": "req"},
    "ollama": {"tokens_limit": None, "requests_limit": None, "unit": "unlimited"},
}


def _fmt_quota_num(val: Optional[float]) -> str:
    if val is None:
        return "0"
    v = float(val)
    if v >= 1_000_000:
        return f"{v / 1_000_000:.2f}M".rstrip("0").rstrip(".")
    if v >= 10_000:
        return f"{v / 1_000:.1f}K".rstrip("0").rstrip(".")
    if v.is_integer():
        return f"{int(v):,}"
    return f"{v:.2f}"


def build_quota_summary(
    provider: str,
    status: KeyStatus,
    usage_row: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build normalized quota_summary combining live headers, OpenRouter balance, and baselines."""
    if provider == "ollama":
        if status == KeyStatus.UNCONFIGURED:
            return {
                "tokens_left": None,
                "tokens_limit": None,
                "requests_left": None,
                "requests_limit": None,
                "percent_left": 0.0,
                "reset_at": "",
                "source": "unlimited",
                "display_text": "Ollama offline",
            }
        return {
            "tokens_left": None,
            "tokens_limit": None,
            "requests_left": None,
            "requests_limit": None,
            "percent_left": 100.0,
            "reset_at": "",
            "source": "unlimited",
            "display_text": "∞ Unlimited (Local RTX 5090)",
        }

    if status in (KeyStatus.EXPIRED_OR_PAID_ONLY, KeyStatus.INVALID_KEY):
        return {
            "tokens_left": 0,
            "tokens_limit": 0,
            "requests_left": 0,
            "requests_limit": 0,
            "percent_left": 0.0,
            "reset_at": "",
            "source": "quarantined",
            "display_text": "$0 Locked (0 left)",
        }

    base = PROVIDER_QUOTA_BASELINES.get(provider, {"tokens_limit": None, "requests_limit": 1_000, "unit": "req"})
    row = usage_row or {}
    tok_used = int(row.get("tokens_used_today") or 0)
    req_used = int(row.get("requests_used_today") or 0)
    h_rem_tok = row.get("header_remaining_tokens")
    h_lim_tok = row.get("header_limit_tokens")
    h_rem_req = row.get("header_remaining_requests")
    h_lim_req = row.get("header_limit_requests")
    bal_rem = row.get("balance_remaining")
    bal_lim = row.get("balance_limit")
    reset_at = row.get("reset_at") or ""

    if status == KeyStatus.UNCONFIGURED:
        return {
            "tokens_left": None,
            "tokens_limit": base.get("tokens_limit"),
            "requests_left": None,
            "requests_limit": base.get("requests_limit"),
            "percent_left": 0.0,
            "reset_at": "",
            "source": "estimated_daily",
            "display_text": "No key configured",
        }

    # Priority 1: Live API balance (e.g., OpenRouter /auth/key limit_remaining or daily cap)
    if provider == "openrouter_free" and row.get("source") == "api_balance":
        if bal_rem is not None and bal_lim is not None and bal_lim > 0:
            pct = round(max(0.0, min(100.0, (bal_rem / bal_lim) * 100.0)), 1)
            return {
                "tokens_left": None,
                "tokens_limit": None,
                "requests_left": int(max(0, (base["requests_limit"] or 200) - req_used)),
                "requests_limit": base["requests_limit"],
                "percent_left": pct,
                "reset_at": reset_at,
                "source": "api_balance",
                "display_text": f"${bal_rem:.2f} / ${bal_lim:.2f} bal",
            }
        lim_req = h_lim_req or base["requests_limit"] or 200
        rem_req = h_rem_req if h_rem_req is not None else max(0, lim_req - req_used)
        pct = round(max(0.0, min(100.0, (rem_req / lim_req) * 100.0)), 1) if lim_req else 100.0
        return {
            "tokens_left": None,
            "tokens_limit": None,
            "requests_left": int(rem_req),
            "requests_limit": int(lim_req),
            "percent_left": pct,
            "reset_at": reset_at,
            "source": "api_balance",
            "display_text": f"{_fmt_quota_num(rem_req)} / {_fmt_quota_num(lim_req)} req left",
        }

    # Priority 2: Live x-ratelimit-* headers captured from provider responses
    if h_rem_tok is not None or h_rem_req is not None:
        tokens_limit = int(h_lim_tok) if h_lim_tok else base.get("tokens_limit")
        tokens_left = int(h_rem_tok) if h_rem_tok is not None else (
            max(0, int(tokens_limit) - tok_used) if tokens_limit else None
        )
        requests_limit = int(h_lim_req) if h_lim_req else base.get("requests_limit")
        requests_left = int(h_rem_req) if h_rem_req is not None else (
            max(0, int(requests_limit) - req_used) if requests_limit else None
        )

        pct_candidates = []
        if tokens_left is not None and tokens_limit:
            pct_candidates.append((tokens_left / tokens_limit) * 100.0)
        if requests_left is not None and requests_limit:
            pct_candidates.append((requests_left / requests_limit) * 100.0)
        pct = round(max(0.0, min(100.0, min(pct_candidates))), 1) if pct_candidates else 100.0

        if tokens_left is not None and tokens_limit:
            disp = f"{_fmt_quota_num(tokens_left)} / {_fmt_quota_num(tokens_limit)} tok"
            if requests_left is not None and requests_limit:
                disp += f" ({_fmt_quota_num(requests_left)}/{_fmt_quota_num(requests_limit)} req)"
        elif requests_left is not None and requests_limit:
            disp = f"{_fmt_quota_num(requests_left)} / {_fmt_quota_num(requests_limit)} req left"
        else:
            disp = "Active (live)"

        return {
            "tokens_left": tokens_left,
            "tokens_limit": tokens_limit,
            "requests_left": requests_left,
            "requests_limit": requests_limit,
            "percent_left": pct,
            "reset_at": reset_at,
            "source": "live_header",
            "display_text": disp,
        }

    # Priority 3: Baseline minus local daily usage
    tokens_limit = base.get("tokens_limit")
    requests_limit = base.get("requests_limit")
    tokens_left = max(0, tokens_limit - tok_used) if tokens_limit else None
    requests_left = max(0, requests_limit - req_used) if requests_limit else None
    pct = 100.0
    if base.get("unit") == "tok" and tokens_limit:
        pct = round((tokens_left / tokens_limit) * 100.0, 1)
        disp = f"{_fmt_quota_num(tokens_left)} / {_fmt_quota_num(tokens_limit)} tok left"
    elif requests_limit:
        pct = round((requests_left / requests_limit) * 100.0, 1)
        unit_lbl = "credits" if base.get("unit") == "credits" else "req left"
        disp = f"{_fmt_quota_num(requests_left)} / {_fmt_quota_num(requests_limit)} {unit_lbl}"
    else:
        disp = "Active"

    return {
        "tokens_left": tokens_left,
        "tokens_limit": tokens_limit,
        "requests_left": requests_left,
        "requests_limit": requests_limit,
        "percent_left": max(0.0, min(100.0, pct)),
        "reset_at": reset_at,
        "source": "estimated_daily",
        "display_text": disp,
    }


def mask_secret(value: str) -> str:
    """Mask API keys safely so raw secrets are never returned or logged."""
    clean = (value or "").strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return f"{clean[:2]}****"
    return f"{clean[:4]}****{clean[-4:]}"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ProviderKeyReport:
    provider: str
    display_name: str
    env_var: str
    masked_key: str
    status: KeyStatus
    http_code: Optional[int] = None
    model: str = ""
    latency_ms: float = 0.0
    error: str = ""
    last_checked: Optional[str] = None
    disabled_by_spend_lock: bool = False
    signup_url: str = ""
    billing_unsubscribe_url: str = ""
    auth_type: str = "api_key"
    project_id: str = ""
    quota_summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data


class KeyWatchdog:
    """Probes all 19 providers periodically and enforces strict $0 spend lock."""

    def __init__(self, env_path: Path = DEFAULT_ENV_PATH):
        self.env_path = env_path
        self.spend_lock_enabled: bool = True
        self.last_full_probe: Optional[str] = None
        self._reports: Dict[str, ProviderKeyReport] = {}
        self._task: Optional[asyncio.Task] = None
        self._probe_lock = asyncio.Lock()
        self._init_defaults()

    def _init_defaults(self) -> None:
        for name in PROVIDER_REGISTRY:
            self._reports[name] = self._build_initial_report(name)

    def _masked_key_for(self, name: str) -> str:
        if name == "ollama":
            return "<LOCAL>"
        if name == "google_vertex_adc":
            try:
                return "<ADC>" if get_provider(name).is_configured() else ""
            except Exception:
                return ""
        env_var = PROVIDER_META.get(name, {}).get("env_var", "")
        return mask_secret(os.getenv(env_var, "")) if env_var else ""

    def _build_initial_report(self, name: str) -> ProviderKeyReport:
        meta = PROVIDER_META.get(name, {})
        try:
            provider = get_provider(name)
            model = getattr(provider, "model", "")
            configured = provider.is_configured()
        except Exception:
            model = ""
            configured = False

        status = KeyStatus.ACTIVE_FREE if (name == "ollama") else (
            KeyStatus.RATE_LIMITED_TEMP if configured else KeyStatus.UNCONFIGURED
        )
        # Keep initial configured state unblocked until probed, unconfigured cleanly flagged
        if not configured:
            status = KeyStatus.UNCONFIGURED
        return ProviderKeyReport(
            provider=name,
            display_name=meta.get("display_name", name),
            env_var=meta.get("env_var", ""),
            masked_key=self._masked_key_for(name),
            status=status,
            model=model,
            last_checked=None,
            disabled_by_spend_lock=False,
            signup_url=meta.get("signup_url", ""),
            billing_unsubscribe_url=meta.get("billing_unsubscribe_url", ""),
            auth_type=meta.get("auth_type", "local" if name == "ollama" else "api_key"),
            project_id=meta.get("project_id", ""),
        )

    def _sync_circuit_breaker(self, name: str, status: KeyStatus, error: str, http_code: Optional[int]) -> bool:
        """Apply strict $0 spend lock against circuit breaker for paid/invalid providers."""
        breaker = get_circuit_breaker()
        if self.spend_lock_enabled and status in (KeyStatus.EXPIRED_OR_PAID_ONLY, KeyStatus.INVALID_KEY):
            breaker.record_failure(name, error or status.value, status_code=http_code or 402)
            state = breaker._get_state(name)
            state.cooldown_until = time.time() + SPEND_LOCK_COOLDOWN_SECONDS
            return True
        if status == KeyStatus.RATE_LIMITED_TEMP:
            breaker.record_failure(name, error or "rate_limited", status_code=http_code or 429)
            return False
        if status == KeyStatus.ACTIVE_FREE:
            breaker.reset(name)
            return False
        return False

    def is_provider_allowed(self, name: str) -> bool:
        """Return False if disabled by strict $0 spend lock."""
        if not self.spend_lock_enabled:
            return True
        resolved = resolve_provider_name(name)
        report = self._reports.get(resolved)
        if report is None:
            return True
        return not report.disabled_by_spend_lock

    async def _fetch_openrouter_key_balance(self, api_key: str) -> Optional[Dict[str, Any]]:
        """Query GET https://openrouter.ai/api/v1/auth/key for live free quota/credits."""
        if not api_key:
            return None
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(
                    "https://openrouter.ai/api/v1/auth/key",
                    headers={"Authorization": f"Bearer {api_key}"},
                    timeout=8.0,
                )
            if r.status_code != 200:
                return None
            data = r.json().get("data") or {}
            usage_daily = int(data.get("usage_daily") or 0)
            limit_val = data.get("limit")
            limit_rem = data.get("limit_remaining")
            is_free = bool(data.get("is_free_tier", True))
            from app.services.memory_store import get_memory_store
            headers_sim = {}
            if is_free and limit_rem is None:
                rem_req = max(0, 200 - usage_daily)
                headers_sim = {
                    "x-ratelimit-remaining-requests": str(rem_req),
                    "x-ratelimit-limit-requests": "200",
                }
            get_memory_store().record_provider_usage(
                provider="openrouter_free",
                tokens_used=0,
                requests_delta=0,
                headers=headers_sim,
                balance_remaining=float(limit_rem) if limit_rem is not None else None,
                balance_limit=float(limit_val) if limit_val is not None else None,
                source="api_balance",
            )
            return data
        except Exception:
            return None

    async def probe_provider(self, name: str) -> ProviderKeyReport:
        """Probe a single provider cleanly with minimal token/status check."""
        resolved = resolve_provider_name(name)
        meta = PROVIDER_META.get(resolved, {})
        provider = get_provider(resolved)
        model = getattr(provider, "model", "")
        masked = self._masked_key_for(resolved)
        now = _now_iso()

        if resolved != "ollama" and not provider.is_configured():
            report = ProviderKeyReport(
                provider=resolved,
                display_name=meta.get("display_name", resolved),
                env_var=meta.get("env_var", ""),
                masked_key="",
                status=KeyStatus.UNCONFIGURED,
                model=model,
                last_checked=now,
                disabled_by_spend_lock=False,
                signup_url=meta.get("signup_url", ""),
                billing_unsubscribe_url=meta.get("billing_unsubscribe_url", ""),
            )
            self._reports[resolved] = report
            return report

        start = time.time()
        status = KeyStatus.UNCONFIGURED
        http_code: Optional[int] = None
        error = ""

        try:
            if resolved == "ollama":
                base_url = getattr(provider, "base_url", "http://localhost:11434")
                async with httpx.AsyncClient() as client:
                    tags_resp = await client.get(f"{base_url}/api/tags", timeout=4.0)
                    tags_resp.raise_for_status()
                    models = [m.get("name", "") for m in tags_resp.json().get("models", [])]
                http_code = 200
                if models and model not in models:
                    model = models[0]
                status = KeyStatus.ACTIVE_FREE if models else KeyStatus.UNCONFIGURED
                if not models:
                    error = "No local Ollama models installed"
            elif resolved == "google_vertex_adc":
                # Lightweight max_output_tokens=5 probe on gemini-3.8-flash (with automatic fallback)
                probe_model = getattr(provider, "fallback_model", "gemini-3.8-flash")
                resp = await asyncio.wait_for(
                    provider.execute_chat(
                        [{"role": "user", "content": "OK"}],
                        max_tokens=5,
                        model=probe_model,
                    ),
                    timeout=15.0,
                )
                if is_demo_response(resp):
                    status = KeyStatus.UNCONFIGURED
                    error = "GCP ADC credentials missing"
                else:
                    http_code = 200
                    status = KeyStatus.ACTIVE_FREE
                    model = resp.model or probe_model
            else:
                if resolved == "openrouter_free":
                    await self._fetch_openrouter_key_balance(getattr(provider, "api_key", ""))
                # Send minimal probe via provider (captures rate-limit headers & usage)
                resp = await asyncio.wait_for(provider.execute("Reply OK"), timeout=12.0)
                if is_demo_response(resp):
                    status = KeyStatus.UNCONFIGURED
                    error = "No API key configured"
                else:
                    http_code = 200
                    status = KeyStatus.ACTIVE_FREE
                    model = resp.model or model
                    if getattr(resp, "rate_limit_headers", None):
                        from app.services.memory_store import get_memory_store
                        get_memory_store().record_provider_usage(
                            provider=resolved,
                            tokens_used=0,
                            requests_delta=0,
                            headers=resp.rate_limit_headers,
                            source="live_header",
                        )
        except httpx.HTTPStatusError as exc:
            http_code = exc.response.status_code
            body_preview = exc.response.text[:160].replace("\n", " ")
            error = f"HTTP {http_code}: {body_preview}"
            try:
                from app.services.providers import _capture_rate_limit_headers
                from app.services.memory_store import get_memory_store
                hdrs = _capture_rate_limit_headers(exc.response.headers)
                if hdrs:
                    get_memory_store().record_provider_usage(
                        provider=resolved, tokens_used=0, requests_delta=0, headers=hdrs
                    )
            except Exception:
                pass
            if http_code in (402, 403, 412):
                status = KeyStatus.EXPIRED_OR_PAID_ONLY
            elif http_code == 401:
                status = KeyStatus.INVALID_KEY
            elif http_code in (404, 410):
                # fireworks returns 404 on chat or 412 on /models; classify billing/account suspended as expired if known
                status = KeyStatus.INVALID_KEY
            elif http_code == 429 or http_code >= 500:
                status = KeyStatus.RATE_LIMITED_TEMP
            else:
                status = KeyStatus.INVALID_KEY
        except Exception as exc:
            code, reason = classify_exception(exc)
            http_code = code
            error = reason
            if resolved == "ollama":
                status = KeyStatus.UNCONFIGURED
                error = f"Ollama unreachable: {reason}"
            else:
                status = KeyStatus.RATE_LIMITED_TEMP

        latency_ms = round((time.time() - start) * 1000, 1)
        disabled = self._sync_circuit_breaker(resolved, status, error, http_code)

        if status in (KeyStatus.EXPIRED_OR_PAID_ONLY, KeyStatus.INVALID_KEY):
            try:
                from app.services.memory_store import get_memory_store
                get_memory_store().add_notification(
                    category="key_watchdog",
                    severity="warning",
                    title=f"{meta.get('display_name', resolved)}: {status.value}",
                    message=error or f"{resolved} locked under $0 spend protection.",
                    action_url=meta.get("billing_unsubscribe_url") or meta.get("signup_url", ""),
                    provider=resolved,
                )
            except Exception:
                pass

        usage_row = None
        try:
            from app.services.memory_store import get_memory_store
            usage_row = get_memory_store().get_provider_quota_usage(resolved)
        except Exception:
            pass

        report = ProviderKeyReport(
            provider=resolved,
            display_name=meta.get("display_name", resolved),
            env_var=meta.get("env_var", ""),
            masked_key=masked,
            status=status,
            http_code=http_code,
            model=model,
            latency_ms=latency_ms,
            error=error,
            last_checked=now,
            disabled_by_spend_lock=disabled,
            signup_url=meta.get("signup_url", ""),
            billing_unsubscribe_url=meta.get("billing_unsubscribe_url", ""),
            auth_type=meta.get("auth_type", "local" if resolved == "ollama" else "api_key"),
            project_id=meta.get("project_id", ""),
            quota_summary=build_quota_summary(resolved, status, usage_row),
        )
        self._reports[resolved] = report
        return report

    async def probe_all_providers(self) -> Dict[str, Any]:
        """Probe all 19 registered providers concurrently and enforce spend lock."""
        async with self._probe_lock:
            names = list(PROVIDER_REGISTRY.keys())
            await asyncio.gather(*(self.probe_provider(n) for n in names))
            self.last_full_probe = _now_iso()
            return self.get_status_dict()

    def get_status_dict(self) -> Dict[str, Any]:
        """Return sorted status report, summary counts, and live quota summaries (no raw secrets)."""
        items: List[Dict[str, Any]] = []
        counts = {s.value.lower(): 0 for s in KeyStatus}
        try:
            from app.services.memory_store import get_memory_store
            all_usage = get_memory_store().get_all_quota_usage()
        except Exception:
            all_usage = {}

        for name in PROVIDER_REGISTRY:
            rep = self._reports.get(name) or self._build_initial_report(name)
            rep.masked_key = self._masked_key_for(name)
            rep.quota_summary = build_quota_summary(name, rep.status, all_usage.get(name))
            counts[rep.status.value.lower()] += 1
            items.append(rep.to_dict())
        counts["total"] = len(items)
        return {
            "spend_lock_enabled": self.spend_lock_enabled,
            "last_full_probe": self.last_full_probe,
            "summary": counts,
            "providers": items,
        }

    async def update_env_key(self, provider: str, api_key: str) -> ProviderKeyReport:
        """Update or remove a provider API key in backend/.env and os.environ, then re-probe."""
        resolved = resolve_provider_name(provider)
        meta = PROVIDER_META.get(resolved)
        if not meta:
            raise ValueError(f"Unknown provider: {provider}")
        env_var = meta.get("env_var", "")
        if not env_var:
            raise ValueError(f"Provider '{resolved}' does not use an API key")

        clean_key = (api_key or "").strip()
        if clean_key:
            os.environ[env_var] = clean_key
        else:
            os.environ.pop(env_var, None)

        self._write_env_var(env_var, clean_key)
        get_circuit_breaker().reset(resolved)
        if resolved in self._reports:
            self._reports[resolved].disabled_by_spend_lock = False
        return await self.probe_provider(resolved)

    def _write_env_var(self, env_var: str, value: str) -> None:
        lines: List[str] = []
        if self.env_path.exists():
            lines = self.env_path.read_text(encoding="utf-8").splitlines()
        prefix = f"{env_var}="
        replaced = False
        new_lines: List[str] = []
        for line in lines:
            if line.strip().startswith(prefix):
                if value:
                    new_lines.append(f"{env_var}={value}")
                replaced = True
            else:
                new_lines.append(line)
        if not replaced and value:
            new_lines.append(f"{env_var}={value}")
        self.env_path.parent.mkdir(parents=True, exist_ok=True)
        self.env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    async def _periodic_runner(self, interval_seconds: int) -> None:
        while True:
            try:
                await self.probe_all_providers()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            await asyncio.sleep(interval_seconds)

    def start_periodic_loop(self, interval_seconds: int = 21_600) -> None:
        """Start background 6-hour key watchdog task on FastAPI startup."""
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(self._periodic_runner(interval_seconds))

    async def stop_periodic_loop(self) -> None:
        """Cancel background watchdog task cleanly on shutdown."""
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None


_watchdog_instance: Optional[KeyWatchdog] = None


def get_key_watchdog() -> KeyWatchdog:
    global _watchdog_instance
    if _watchdog_instance is None:
        _watchdog_instance = KeyWatchdog()
    return _watchdog_instance
