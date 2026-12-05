"""
Circuit Breaker and Fallback Strategy for AI Query Router.

This module provides resilient request routing with automatic failover,
circuit breaking, and intelligent provider selection for AI model queries.
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import httpx

from app.services.providers import (
    ProviderResponse,
    resolve_provider_name,
    is_demo_response,
    get_configured_providers,
)


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker behavior."""
    failure_threshold: int = 3
    rate_limit_cooldown: float = 60.0
    auth_cooldown: float = 300.0
    failure_cooldown: float = 30.0
    half_open_initial_timeout: float = 5.0


@dataclass
class ProviderCircuitState:
    """Per-provider circuit breaker state."""
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    last_failure_time: float = 0.0
    last_success_time: float = 0.0
    consecutive_failures: int = 0
    failure_reasons: List[str] = field(default_factory=list)
    cooldown_until: float = 0.0
    half_open_timeout: float = 5.0


class AllProvidersFailedError(RuntimeError):
    """Raised when all providers fail to respond successfully."""
    
    def __init__(self, errors: List[str], attempted: List[str]):
        self.errors = errors
        self.attempted = attempted
        super().__init__(f"All providers failed: {'; '.join(errors)}")


def classify_exception(exc: Exception) -> Tuple[Optional[int], str]:
    """
    Classify an exception into HTTP status code and reason string.
    
    Args:
        exc: The exception to classify.
        
    Returns:
        Tuple of (status_code, reason) where status_code may be None
        for non-HTTP errors.
    """
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        reason = f"HTTP {status_code}"
        return status_code, reason
    
    if isinstance(exc, httpx.TimeoutException):
        return None, "timeout"
    
    if isinstance(exc, httpx.ConnectError):
        return None, "connection_error"
    
    if isinstance(exc, httpx.ReadError):
        return None, "read_error"
    
    if isinstance(exc, httpx.WriteError):
        return None, "write_error"
    
    if isinstance(exc, ValueError):
        return None, "value_error"
    
    if isinstance(exc, RuntimeError):
        return None, "runtime_error"
    
    return None, str(type(exc).__name__)


class CircuitBreaker:
    """
    Thread-safe circuit breaker for provider resilience.
    
    Manages per-provider circuit states with configurable failure thresholds
    and cooldown periods based on failure type.
    """
    
    _instance: Optional['CircuitBreaker'] = None
    _lock: asyncio.Lock = asyncio.Lock()
    
    def __init__(self, config: Optional[CircuitBreakerConfig] = None):
        """
        Initialize circuit breaker.
        
        Args:
            config: Optional configuration override.
        """
        self._config = config or CircuitBreakerConfig()
        self._states: Dict[str, ProviderCircuitState] = OrderedDict()
        self._lock = asyncio.Lock()
    
    @classmethod
    async def get_instance(cls) -> 'CircuitBreaker':
        """Get singleton instance (async-safe)."""
        if cls._instance is None:
            async with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance
    
    def _get_state(self, provider: str) -> ProviderCircuitState:
        """Get or create state for provider."""
        if provider not in self._states:
            self._states[provider] = ProviderCircuitState()
        return self._states[provider]
    
    def _determine_cooldown(self, status_code: Optional[int], reason: str) -> float:
        """Determine cooldown duration based on failure type."""
        if status_code is not None:
            if status_code in (401, 402, 404, 410, 412):
                return self._config.auth_cooldown
            if status_code == 429:
                return self._config.rate_limit_cooldown
            if 500 <= status_code < 600:
                return self._config.failure_cooldown
        
        if reason in ("timeout", "connection_error", "read_error", "write_error"):
            return self._config.failure_cooldown
        
        return self._config.failure_cooldown
    
    def can_execute(self, provider: str) -> bool:
        """
        Check if provider can execute a request.
        
        Args:
            provider: Provider name to check.
            
        Returns:
            True if request can proceed, False if circuit is open.
        """
        state = self._get_state(provider)
        current_time = time.time()
        
        if state.state == CircuitState.OPEN:
            if current_time >= state.cooldown_until:
                state.state = CircuitState.HALF_OPEN
                state.half_open_timeout = current_time + self._config.half_open_initial_timeout
            else:
                return False
        
        if state.state == CircuitState.HALF_OPEN:
            if current_time > state.half_open_timeout:
                state.state = CircuitState.OPEN
                state.cooldown_until = current_time + self._config.failure_cooldown
                return False
        
        return True
    
    def record_success(self, provider: str) -> None:
        """
        Record successful request for provider.
        
        Args:
            provider: Provider name.
        """
        state = self._get_state(provider)
        current_time = time.time()
        
        state.state = CircuitState.CLOSED
        state.failure_count = 0
        state.consecutive_failures = 0
        state.last_success_time = current_time
        state.last_failure_time = 0.0
        state.failure_reasons.clear()
    
    def record_failure(self, provider: str, reason: str = '', status_code: Optional[int] = None) -> None:
        """
        Record failed request for provider.
        
        Args:
            provider: Provider name.
            reason: Failure reason string.
            status_code: Optional HTTP status code.
        """
        state = self._get_state(provider)
        current_time = time.time()
        
        state.failure_count += 1
        state.consecutive_failures += 1
        state.last_failure_time = current_time
        
        if reason:
            state.failure_reasons.append(reason)
        
        cooldown = self._determine_cooldown(status_code, reason)
        immediate_open = status_code in (401, 402, 404, 410, 412, 429) or state.state == CircuitState.HALF_OPEN
        
        if immediate_open or state.consecutive_failures >= self._config.failure_threshold:
            state.state = CircuitState.OPEN
            state.cooldown_until = current_time + cooldown
    
    def get_status(self) -> Dict[str, Any]:
        """
        Get current status of all providers.
        
        Returns:
            Dictionary mapping provider names to their circuit states.
        """
        current_time = time.time()
        status = {}
        
        for provider, state in self._states.items():
            is_open = state.state == CircuitState.OPEN
            if is_open and current_time >= state.cooldown_until:
                state.state = CircuitState.HALF_OPEN
            
            status[provider] = {
                'state': state.state.value,
                'failure_count': state.failure_count,
                'consecutive_failures': state.consecutive_failures,
                'last_failure': state.last_failure_time,
                'last_success': state.last_success_time,
                'cooldown_until': state.cooldown_until,
                'is_available': self.can_execute(provider),
            }
        
        return status
    
    def reset(self, provider: Optional[str] = None) -> None:
        """
        Reset circuit breaker state.
        
        Args:
            provider: Specific provider to reset, or None for all.
        """
        if provider is None:
            self._states.clear()
        elif provider in self._states:
            state = self._states[provider]
            state.state = CircuitState.CLOSED
            state.failure_count = 0
            state.consecutive_failures = 0
            state.last_failure_time = 0.0
            state.last_success_time = 0.0
            state.failure_reasons.clear()
            state.cooldown_until = 0.0


def get_circuit_breaker() -> CircuitBreaker:
    """Get module-level circuit breaker singleton."""
    if CircuitBreaker._instance is None:
        CircuitBreaker._instance = CircuitBreaker()
    return CircuitBreaker._instance


class FallbackStrategy:
    """
    Fallback strategy for provider selection and failover.
    
    Manages candidate provider lists and executes requests with automatic
    failover when primary providers fail.
    """
    
    DEFAULT_PRIORITY = [
        'groq', 'google_ai_studio', 'google_vertex_adc', 'google_ai_pro', 'openrouter_free', 'nvidia_nim',
        'cerebras', 'mistral', 'sambanova', 'huggingface', 'fireworks_ai',
        'deepseek', 'together_ai', 'xai', 'openai', 'anthropic', 'ollama'
    ]
    
    def __init__(self, circuit_breaker: Optional[CircuitBreaker] = None):
        """
        Initialize fallback strategy.
        
        Args:
            circuit_breaker: Optional circuit breaker instance.
        """
        self._circuit_breaker = circuit_breaker or get_circuit_breaker()
    
    def _resolve_and_filter_candidates(
        self,
        candidates: List[str],
        configured_providers: set
    ) -> List[str]:
        """Resolve provider names and filter to configured ones."""
        resolved = []
        for name in candidates:
            resolved_name = resolve_provider_name(name)
            if resolved_name in configured_providers:
                resolved.append(resolved_name)
        return resolved
    
    def _is_spend_allowed(self, provider: str) -> bool:
        """Check key watchdog strict $0 spend lock without circular import."""
        try:
            from app.services.key_watchdog import get_key_watchdog
            return get_key_watchdog().is_provider_allowed(provider)
        except Exception:
            return True

    def build_candidate_list(
        self,
        primary_or_preferred: Optional[List[str]] = None,
        requested_model: Optional[str] = None,
        extra_fallbacks: Optional[List[str]] = None
    ) -> List[str]:
        """
        Build prioritized list of candidate providers.
        """
        configured = get_configured_providers()
        candidates = []
        seen = set()
        deferred_unconfigured = []
        
        if primary_or_preferred:
            for provider in primary_or_preferred:
                resolved = resolve_provider_name(provider)
                if resolved not in seen and self._is_spend_allowed(resolved):
                    if resolved in configured:
                        candidates.append(resolved)
                        seen.add(resolved)
                    else:
                        deferred_unconfigured.append(resolved)
        
        for provider in self.DEFAULT_PRIORITY:
            if provider in configured and provider not in seen and self._is_spend_allowed(provider):
                candidates.append(provider)
                seen.add(provider)
        
        if extra_fallbacks:
            for provider in extra_fallbacks:
                resolved = resolve_provider_name(provider)
                if resolved not in seen and resolved in configured and self._is_spend_allowed(resolved):
                    candidates.append(resolved)
                    seen.add(resolved)
        
        if not candidates:
            for resolved in deferred_unconfigured:
                if resolved not in seen and self._is_spend_allowed(resolved):
                    candidates.append(resolved)
                    seen.add(resolved)
        
        return candidates
    
    def _get_available_candidates(
        self,
        candidates: List[str]
    ) -> List[str]:
        """Filter candidates to spend-allowed providers with open circuits avoided."""
        spend_safe = [p for p in candidates if self._is_spend_allowed(p)]
        available = [p for p in spend_safe if self._circuit_breaker.can_execute(p)]
        return available if available else spend_safe
    
    async def execute_with_fallback(
        self,
        candidates: List[str],
        runner: Callable[[str], Any],
        **kwargs
    ) -> Tuple[ProviderResponse, str, List[str]]:
        """
        Execute request with automatic failover.
        
        Args:
            candidates: List of provider names to try.
            runner: Async callable that takes provider name and returns ProviderResponse.
            **kwargs: Additional arguments passed to runner.
            
        Returns:
            Tuple of (response, successful_provider, error_list).
            
        Raises:
            AllProvidersFailedError: When all providers fail.
        """
        errors: List[str] = []
        attempted: List[str] = []
        
        available = self._get_available_candidates(candidates)
        
        if not available:
            available = candidates
        
        for provider in available:
            if provider in attempted:
                continue
            
            attempted.append(provider)
            
            try:
                response = await runner(provider, **kwargs)
                
                if is_demo_response(response):
                    error_msg = f"{provider}: demo mode response"
                    errors.append(error_msg)
                    self._circuit_breaker.record_failure(provider, "demo_response")
                    continue
                
                self._circuit_breaker.record_success(provider)
                return response, provider, errors
                
            except httpx.HTTPStatusError as e:
                status_code = e.response.status_code
                reason = f"HTTP {status_code}"
                errors.append(f"{provider}: {reason}")
                self._circuit_breaker.record_failure(provider, reason, status_code)
                
            except httpx.TimeoutException as e:
                reason = "timeout"
                errors.append(f"{provider}: {reason}")
                self._circuit_breaker.record_failure(provider, reason)
                
            except httpx.ConnectError as e:
                reason = "connection_error"
                errors.append(f"{provider}: {reason}")
                self._circuit_breaker.record_failure(provider, reason)
                
            except (ValueError, RuntimeError) as e:
                reason = str(e)
                errors.append(f"{provider}: {reason}")
                self._circuit_breaker.record_failure(provider, reason)
                
            except Exception as e:
                status_code, reason = classify_exception(e)
                errors.append(f"{provider}: {reason}")
                self._circuit_breaker.record_failure(provider, reason, status_code)
        
        raise AllProvidersFailedError(errors, attempted)


def get_fallback_strategy() -> FallbackStrategy:
    """Get module-level fallback strategy singleton."""
    if not hasattr(get_fallback_strategy, '_instance'):
        get_fallback_strategy._instance = FallbackStrategy()
    return get_fallback_strategy._instance


__all__ = [
    'CircuitBreaker',
    'CircuitBreakerConfig',
    'CircuitState',
    'ProviderCircuitState',
    'FallbackStrategy',
    'AllProvidersFailedError',
    'classify_exception',
    'get_circuit_breaker',
    'get_fallback_strategy',
]