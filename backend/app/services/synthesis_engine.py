from dataclasses import dataclass, field
from typing import List, Dict, Optional
from enum import Enum
import asyncio
import time


class SynthesisStrategy(Enum):
    BEST_OF_N = "best_of_n"  # Pick the single best response
    MERGE_UNIQUE = "merge_unique"  # Merge unique insights from all
    VOTE = "vote"  # Majority voting on facts
    WEIGHTED = "weighted"  # Weight by quality scores


@dataclass
class ProviderResponse:
    """Response from a single provider."""
    provider: str
    model: str
    content: str
    latency_ms: float
    tokens_used: int
    cost: float
    quality_score: float = 0.0


@dataclass
class SynthesizedResponse:
    """Final synthesized response."""
    content: str
    strategy_used: SynthesisStrategy
    confidence: float
    source_responses: List[ProviderResponse]
    selected_provider: str
    total_latency_ms: float
    total_cost: float
    quality_scores: Dict[str, float] = field(default_factory=dict)


class SynthesisEngine:
    """Compare and synthesize responses from multiple free-tier providers."""

    def __init__(self, strategy: SynthesisStrategy = SynthesisStrategy.BEST_OF_N):
        self.strategy = strategy
        self.min_confidence_threshold = 0.6

    async def synthesize(
        self, 
        responses: List[ProviderResponse],
        query: str
    ) -> SynthesizedResponse:
        """Synthesize multiple responses into the best answer."""
        
        start_time = time.time()
        
        if not responses:
            raise ValueError("No responses to synthesize")
        
        if len(responses) == 1:
            return self._single_response(responses[0])
        
        # Apply synthesis strategy
        if self.strategy == SynthesisStrategy.BEST_OF_N:
            result = self._best_of_n(responses)
        elif self.strategy == SynthesisStrategy.MERGE_UNIQUE:
            result = await self._merge_unique(responses)
        elif self.strategy == SynthesisStrategy.VOTE:
            result = self._majority_vote(responses)
        elif self.strategy == SynthesisStrategy.WEIGHTED:
            result = self._weighted_merge(responses)
        else:
            result = self._best_of_n(responses)
        
        # Calculate total metrics
        total_latency = time.time() - start_time
        total_cost = sum(r.cost for r in responses)
        
        # Build quality scores dict
        quality_scores = {r.provider: r.quality_score for r in responses}
        
        return SynthesizedResponse(
            content=result,
            strategy_used=self.strategy,
            confidence=self._calculate_confidence(responses),
            source_responses=responses,
            selected_provider=self._get_best_provider(responses),
            total_latency_ms=total_latency * 1000,
            total_cost=total_cost,
            quality_scores=quality_scores
        )

    def _single_response(self, response: ProviderResponse) -> SynthesizedResponse:
        """Handle single response case."""
        return SynthesizedResponse(
            content=response.content,
            strategy_used=SynthesisStrategy.BEST_OF_N,
            confidence=0.8,
            source_responses=[response],
            selected_provider=response.provider,
            total_latency_ms=response.latency_ms,
            total_cost=response.cost,
            quality_scores={response.provider: response.quality_score}
        )

    def _best_of_n(self, responses: List[ProviderResponse]) -> str:
        """Select the single best response based on quality score."""
        best = max(responses, key=lambda r: r.quality_score)
        return best.content

    async def _merge_unique(self, responses: List[ProviderResponse]) -> str:
        """Merge unique insights from multiple responses."""
        
        # Sort by quality score descending
        sorted_responses = sorted(
            responses, 
            key=lambda r: r.quality_score, 
            reverse=True
        )
        
        # Use the best response as base
        base = sorted_responses[0].content
        
        # Extract unique points from other responses
        unique_points = []
        for response in sorted_responses[1:]:
            # Simple deduplication - check for unique sentences
            sentences = response.content.split('.')
            for sentence in sentences:
                sentence = sentence.strip()
                if sentence and sentence not in base:
                    unique_points.append(sentence)
        
        # Merge if unique points found
        if unique_points:
            merged = base + "\n\n**Additional Insights:**\n"
            for point in unique_points[:3]:  # Limit to 3 extra points
                merged += f"- {point}\n"
            return merged
        
        return base

    def _majority_vote(self, responses: List[ProviderResponse]) -> str:
        """Use majority voting to determine facts."""
        
        # Simple voting - most common response wins
        content_counts = {}
        for response in responses:
            # Normalize content for comparison
            normalized = response.content.lower().strip()
            if normalized not in content_counts:
                content_counts[normalized] = {
                    'count': 0,
                    'content': response.content,
                    'providers': []
                }
            content_counts[normalized]['count'] += 1
            content_counts[normalized]['providers'].append(response.provider)
        
        # Get majority
        majority = max(content_counts.values(), key=lambda x: x['count'])
        
        # Add voting confidence
        confidence = majority['count'] / len(responses)
        
        if confidence >= 0.5:
            return majority['content']
        else:
            # Fallback to best quality
            return self._best_of_n(responses)

    def _weighted_merge(self, responses: List[ProviderResponse]) -> str:
        """Merge responses weighted by quality scores."""
        
        total_weight = sum(r.quality_score for r in responses)
        
        if total_weight == 0:
            return self._best_of_n(responses)
        
        # Weighted combination - simplified for text
        # In production, would use LLM for intelligent merging
        weighted_content = []
        
        for response in responses:
            weight = response.quality_score / total_weight
            if weight > 0.3:  # Only include significant contributions
                weighted_content.append(response.content)
        
        return weighted_content[0] if weighted_content else responses[0].content

    def _calculate_confidence(self, responses: List[ProviderResponse]) -> float:
        """Calculate confidence in synthesis based on response agreement."""
        
        if len(responses) <= 1:
            return 0.8
        
        # Check quality score agreement
        scores = [r.quality_score for r in responses]
        avg_score = sum(scores) / len(scores)
        variance = sum((s - avg_score) ** 2 for s in scores) / len(scores)
        
        # Lower variance = higher confidence
        agreement = 1 - min(variance * 10, 1)
        
        # Factor in average quality
        confidence = (avg_score * 0.7) + (agreement * 0.3)
        
        return min(confidence, 1.0)

    def _get_best_provider(self, responses: List[ProviderResponse]) -> str:
        """Get the provider with the best quality score."""
        best = max(responses, key=lambda r: r.quality_score)
        return best.provider


class FreeTierMultiRouter:
    """Route queries to multiple free-tier providers for synthesis."""

    FREE_PROVIDERS = {
        "nvidia_nim": {
            "credits_per_month": 1000,
            "rate_limit_per_min": 5,
            "best_for": ["complex_reasoning", "code"],
            "models": ["llama-3.1-405b-instruct", "mixtral-8x22b-instruct"]
        },
        "groq": {
            "credits_per_month": None,  # Unlimited
            "rate_limit_per_min": 30,
            "best_for": ["fast_inference", "chat"],
            "models": ["llama-3.3-70b-versatile", "mixtral-8x7b-32768"]
        },
        "together": {
            "credits_per_month": 5.0,  # $5 free
            "rate_limit_per_min": 20,
            "best_for": ["balanced"],
            "models": ["meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo"]
        },
        "huggingface": {
            "credits_per_month": None,  # Free inference
            "rate_limit_per_min": 10,
            "best_for": ["open_source"],
            "models": ["meta-llama/Meta-Llama-3.1-8B-Instruct"]
        },
        "openai": {
            "credits_per_month": 5.0,  # $5 free credit
            "rate_limit_per_min": 3,
            "best_for": ["general"],
            "models": ["gpt-4o-mini"]
        },
        "google": {
            "credits_per_month": None,  # Free tier
            "rate_limit_per_min": 60,
            "best_for": ["multimodal"],
            "models": ["gemini-1.5-flash"]
        }
    }

    def __init__(self, max_providers: int = 3):
        self.max_providers = max_providers
        self.rate_limiters = {}

    def select_providers(
        self, 
        query_complexity: str,
        domain: str
    ) -> List[str]:
        """Select best free-tier providers for this query."""
        
        scored_providers = []
        
        for name, config in self.FREE_PROVIDERS.items():
            score = self._score_provider(name, config, query_complexity, domain)
            scored_providers.append((name, score))
        
        # Sort by score descending
        scored_providers.sort(key=lambda x: x[1], reverse=True)
        
        # Return top N
        return [p[0] for p in scored_providers[:self.max_providers]]

    def _score_provider(
        self, 
        name: str, 
        config: dict,
        complexity: str,
        domain: str
    ) -> float:
        """Score provider for given query characteristics."""
        
        score = 0.0
        
        # Domain match
        if domain in config.get("best_for", []):
            score += 0.4
        
        # Rate limit availability
        rate_limit = config.get("rate_limit_per_min", 0)
        if rate_limit >= 20:
            score += 0.2
        elif rate_limit >= 10:
            score += 0.1
        
        # Credits availability
        credits = config.get("credits_per_month")
        if credits is None:  # Unlimited
            score += 0.2
        elif credits > 10:
            score += 0.1
        
        # Model quality (heuristic)
        models = config.get("models", [])
        for model in models:
            if "70b" in model or "405b" in model:
                score += 0.2
                break
            elif "8b" in model or "mixtral" in model:
                score += 0.1
                break
        
        return score
