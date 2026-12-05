# AI Query Router — Implementation Pseudocode

> **Date:** July 2026
> **Version:** 1.0
> **Status:** Planning

---

## 1. Query Classification Algorithm

### 1.1 Main Classification Pipeline

```python
class QueryClassifier:
    """Classify queries using NLP and rules."""
    
    def __init__(self):
        self.nlp = spacy.load("en_core_web_sm")
        self.intent_rules = self._load_intent_rules()
        self.complexity_indicators = self._load_complexity_indicators()
    
    async def classify(self, query: str) -> QueryClassification:
        """Classify a query."""
        
        # Preprocess
        processed = self._preprocess(query)
        
        # Detect language
        language = self._detect_language(processed)
        
        # Classify intent
        intent = self._classify_intent(processed)
        
        # Score complexity
        complexity = self._score_complexity(processed, intent)
        
        # Classify domain
        domain = self._classify_domain(processed, intent)
        
        # Assess privacy requirements
        privacy = self._assess_privacy(processed)
        
        # Estimate token count
        token_count = self._estimate_tokens(processed)
        
        return QueryClassification(
            original_query=query,
            processed_text=processed,
            language=language,
            intent=intent,
            complexity=complexity,
            domain=domain,
            privacy_requirement=privacy,
            token_count=token_count
        )
    
    def _preprocess(self, query: str) -> str:
        """Preprocess query text."""
        
        # Lowercase
        text = query.lower()
        
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        
        # Remove special characters (keep basic punctuation)
        text = re.sub(r'[^\w\s.,!?;:\'\"-]', '', text)
        
        return text
    
    def _detect_language(self, text: str) -> str:
        """Detect query language."""
        
        # Use spaCy for language detection
        doc = self.nlp(text[:1000])  # Limit for performance
        
        # Simple heuristic: check character sets
        if re.search(r'[\u4e00-\u9fff]', text):
            return "zh"
        elif re.search(r'[\u3040-\u309f\u30a0-\u30ff]', text):
            return "ja"
        elif re.search(r'[\uac00-\ud7af]', text):
            return "ko"
        elif re.search(r'[\u0400-\u04ff]', text):
            return "ru"
        else:
            return "en"  # Default to English
    
    def _classify_intent(self, text: str) -> Intent:
        """Classify query intent."""
        
        # Rule-based classification
        intent_scores = {}
        
        for intent, keywords in self.intent_rules.items():
            score = sum(1 for keyword in keywords if keyword in text)
            intent_scores[intent] = score
        
        # Get highest scoring intent
        if intent_scores:
            best_intent = max(intent_scores, key=intent_scores.get)
            if intent_scores[best_intent] > 0:
                return best_intent
        
        # Fallback to chat intent
        return Intent.CHAT
    
    def _score_complexity(self, text: str, intent: Intent) -> Complexity:
        """Score query complexity."""
        
        score = 0.0
        
        # Token count factor
        token_count = len(text.split())
        if token_count > 100:
            score += 0.3
        elif token_count > 50:
            score += 0.2
        elif token_count > 20:
            score += 0.1
        
        # Intent factor
        intent_complexity = {
            Intent.CODING: 0.3,
            Intent.ANALYSIS: 0.3,
            Intent.WRITING: 0.2,
            Intent.CREATIVE: 0.2,
            Intent.CHAT: 0.1
        }
        score += intent_complexity.get(intent, 0.1)
        
        # Complexity indicators
        for indicator in self.complexity_indicators:
            if indicator in text:
                score += 0.1
        
        # Determine complexity level
        if score >= 0.6:
            return Complexity.COMPLEX
        elif score >= 0.3:
            return Complexity.MEDIUM
        else:
            return Complexity.SIMPLE
    
    def _classify_domain(self, text: str, intent: Intent) -> Domain:
        """Classify query domain."""
        
        # Domain keywords
        domain_keywords = {
            Domain.TECHNICAL: ["code", "programming", "algorithm", "api", "database", "server"],
            Domain.BUSINESS: ["business", "marketing", "sales", "strategy", "revenue", "customer"],
            Domain.CREATIVE: ["creative", "design", "write", "story", "imagine", "brainstorm"],
            Domain.PERSONAL: ["personal", "help", "advice", "recommend", "suggest", "opinion"]
        }
        
        # Score each domain
        domain_scores = {}
        for domain, keywords in domain_keywords.items():
            score = sum(1 for keyword in keywords if keyword in text)
            domain_scores[domain] = score
        
        # Get highest scoring domain
        if domain_scores:
            best_domain = max(domain_scores, key=domain_scores.get)
            if domain_scores[best_domain] > 0:
                return best_domain
        
        # Default based on intent
        intent_domain_map = {
            Intent.CODING: Domain.TECHNICAL,
            Intent.WRITING: Domain.CREATIVE,
            Intent.ANALYSIS: Domain.BUSINESS,
            Intent.CREATIVE: Domain.CREATIVE,
            Intent.CHAT: Domain.PERSONAL
        }
        
        return intent_domain_map.get(intent, Domain.PERSONAL)
    
    def _assess_privacy(self, text: str) -> PrivacyLevel:
        """Assess privacy requirements."""
        
        # Check for sensitive data patterns
        sensitive_patterns = [
            r'\b\d{3}-\d{2}-\d{4}\b',  # SSN
            r'\b\d{16}\b',  # Credit card
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',  # Email
            r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b',  # Phone
            r'\b\d{1,5}\s\w+\s(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd)\b',  # Address
        ]
        
        for pattern in sensitive_patterns:
            if re.search(pattern, text):
                return PrivacyLevel.CONFIDENTIAL
        
        # Check for business-sensitive keywords
        business_sensitive = ["confidential", "proprietary", "internal", "private", "secret"]
        if any(word in text.lower() for word in business_sensitive):
            return PrivacyLevel.SENSITIVE
        
        return PrivacyLevel.PUBLIC
    
    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count."""
        
        # Simple estimation: ~4 characters per token
        return len(text) // 4
```

### 1.2 Intent Rules Configuration

```python
INTENT_RULES = {
    Intent.CODING: [
        "code", "function", "class", "debug", "error",
        "implement", "algorithm", "syntax", "programming",
        "python", "javascript", "java", "sql", "html", "css",
        "bug", "fix", "refactor", "test", "unit test",
        "api", "endpoint", "database", "query", "schema",
        "git", "commit", "merge", "deploy", "docker",
        "react", "angular", "vue", "node", "express",
        "fastapi", "django", "flask", "spring", "rails"
    ],
    Intent.WRITING: [
        "write", "essay", "article", "blog", "content",
        "copy", "text", "paragraph", "story", "draft",
        "edit", "proofread", "grammar", "spelling",
        "tone", "style", "voice", "narrative",
        "introduction", "conclusion", "summary",
        "headline", "title", "subheading"
    ],
    Intent.ANALYSIS: [
        "analyze", "compare", "evaluate", "explain",
        "summarize", "review", "assess", "calculate",
        "pros and cons", "advantages", "disadvantages",
        "data", "statistics", "trends", "patterns",
        "research", "study", "report", "findings",
        "hypothesis", "theory", "evidence", "conclusion"
    ],
    Intent.CREATIVE: [
        "create", "design", "brainstorm", "imagine",
        "generate", "invent", "compose", "draw",
        "idea", "concept", "theme", "style",
        "logo", "brand", "visual", "graphic",
        "story", "character", "plot", "scene",
        "music", "song", "poem", "art"
    ],
    Intent.CHAT: [
        "hello", "hi", "hey", "how are you",
        "what's up", "tell me", "what is",
        "who are you", "what can you do",
        "help", "explain", "describe"
    ]
}
```

---

## 2. Provider Selection Algorithm

### 2.1 Multi-Criteria Provider Selection

```python
class ProviderSelector:
    """Select optimal provider using multi-criteria optimization."""
    
    def __init__(self):
        self.criteria = [
            QualityCriterion(weight=0.35),
            CostCriterion(weight=0.30),
            LatencyCriterion(weight=0.20),
            ReliabilityCriterion(weight=0.15)
        ]
    
    async def select_provider(
        self,
        classification: QueryClassification,
        providers: List[Provider],
        user_preferences: UserPreferences
    ) -> ProviderSelection:
        """Select optimal provider for query."""
        
        candidates = []
        
        for provider in providers:
            # Check if provider can handle query
            if not await self._can_handle(provider, classification):
                continue
            
            # Calculate criteria scores
            scores = {}
            for criterion in self.criteria:
                score = await criterion.score(provider, classification, user_preferences)
                scores[criterion.name] = score
            
            # Check constraints
            constraints_met = await self._check_constraints(
                provider, classification, user_preferences
            )
            
            if not constraints_met:
                continue
            
            # Calculate total score
            total_score = sum(
                scores[criterion.name] * criterion.weight
                for criterion in self.criteria
            )
            
            candidates.append(ProviderCandidate(
                provider=provider,
                scores=scores,
                total_score=total_score,
                estimated_cost=await provider.estimate_cost(classification),
                estimated_latency=await provider.estimate_latency(classification)
            ))
        
        # Sort by total score
        candidates.sort(key=lambda c: c.total_score, reverse=True)
        
        if not candidates:
            raise NoProviderAvailable("No suitable provider found")
        
        best = candidates[0]
        
        return ProviderSelection(
            provider=best.provider,
            scores=best.scores,
            total_score=best.total_score,
            estimated_cost=best.estimated_cost,
            estimated_latency=best.estimated_latency,
            rationale=self._generate_rationale(best, candidates)
        )
    
    async def _can_handle(
        self,
        provider: Provider,
        classification: QueryClassification
    ) -> bool:
        """Check if provider can handle this query."""
        
        # Check query type support
        if classification.query_type == QueryType.IMAGE:
            if not provider.supports_images:
                return False
        
        if classification.query_type == QueryType.DOCUMENT:
            if not provider.supports_documents:
                return False
        
        # Check language support
        if classification.language not in provider.supported_languages:
            return False
        
        # Check privacy requirements
        if classification.privacy_requirement == PrivacyLevel.CONFIDENTIAL:
            if not provider.supports_confidential:
                return False
        
        return True
    
    async def _check_constraints(
        self,
        provider: Provider,
        classification: QueryClassification,
        preferences: UserPreferences
    ) -> bool:
        """Check if provider meets all constraints."""
        
        # Budget constraint
        if preferences.monthly_budget:
            estimated_cost = await provider.estimate_cost(classification)
            remaining_budget = preferences.monthly_budget - preferences.current_spend
            if estimated_cost > remaining_budget:
                return False
        
        # Quality constraint
        quality_threshold = {
            QualityLevel.HIGH: 0.8,
            QualityLevel.MEDIUM: 0.6,
            QualityLevel.LOW: 0.4
        }.get(classification.quality_requirement, 0.6)
        
        provider_quality = await self._get_provider_quality(provider, classification)
        if provider_quality < quality_threshold:
            return False
        
        # Latency constraint
        if classification.latency_requirement == LatencyLevel.FAST:
            estimated_latency = await provider.estimate_latency(classification)
            if estimated_latency > 2.0:  # 2 seconds
                return False
        
        return True
    
    def _generate_rationale(
        self,
        best: ProviderCandidate,
        all_candidates: List[ProviderCandidate]
    ) -> str:
        """Generate human-readable rationale for selection."""
        
        reasons = []
        
        # Quality reason
        if best.scores.get("quality", 0) > 0.8:
            reasons.append("high quality score")
        
        # Cost reason
        if best.scores.get("cost", 0) > 0.8:
            reasons.append("competitive pricing")
        
        # Latency reason
        if best.scores.get("latency", 0) > 0.8:
            reasons.append("fast response time")
        
        # Reliability reason
        if best.scores.get("reliability", 0) > 0.9:
            reasons.append("high reliability")
        
        return f"Selected for: {', '.join(reasons)}"
```

### 2.2 Quality Criterion Implementation

```python
class QualityCriterion:
    """Quality criterion for provider selection."""
    
    def __init__(self, weight: float):
        self.weight = weight
        self.name = "quality"
    
    async def score(
        self,
        provider: Provider,
        classification: QueryClassification,
        preferences: UserPreferences
    ) -> float:
        """Score provider quality for this query."""
        
        # Get base quality from provider capabilities
        base_quality = self._get_base_quality(provider, classification)
        
        # Get historical quality for similar queries
        historical_quality = await self._get_historical_quality(provider, classification)
        
        # Get provider reliability
        reliability = await self._get_reliability(provider)
        
        # Weighted combination
        if historical_quality is not None:
            return (
                0.4 * base_quality +
                0.4 * historical_quality +
                0.2 * reliability
            )
        else:
            return (
                0.6 * base_quality +
                0.4 * reliability
            )
    
    def _get_base_quality(
        self,
        provider: Provider,
        classification: QueryClassification
    ) -> float:
        """Get base quality score from provider capabilities."""
        
        # Provider quality ratings by intent and complexity
        quality_matrix = {
            "openai": {
                Intent.CODING: {Complexity.SIMPLE: 0.85, Complexity.MEDIUM: 0.90, Complexity.COMPLEX: 0.95},
                Intent.WRITING: {Complexity.SIMPLE: 0.80, Complexity.MEDIUM: 0.85, Complexity.COMPLEX: 0.90},
                Intent.ANALYSIS: {Complexity.SIMPLE: 0.75, Complexity.MEDIUM: 0.85, Complexity.COMPLEX: 0.90},
                Intent.CREATIVE: {Complexity.SIMPLE: 0.80, Complexity.MEDIUM: 0.85, Complexity.COMPLEX: 0.90},
                Intent.CHAT: {Complexity.SIMPLE: 0.75, Complexity.MEDIUM: 0.80, Complexity.COMPLEX: 0.85}
            },
            "anthropic": {
                Intent.CODING: {Complexity.SIMPLE: 0.80, Complexity.MEDIUM: 0.85, Complexity.COMPLEX: 0.90},
                Intent.WRITING: {Complexity.SIMPLE: 0.85, Complexity.MEDIUM: 0.90, Complexity.COMPLEX: 0.95},
                Intent.ANALYSIS: {Complexity.SIMPLE: 0.85, Complexity.MEDIUM: 0.90, Complexity.COMPLEX: 0.95},
                Intent.CREATIVE: {Complexity.SIMPLE: 0.80, Complexity.MEDIUM: 0.85, Complexity.COMPLEX: 0.90},
                Intent.CHAT: {Complexity.SIMPLE: 0.80, Complexity.MEDIUM: 0.85, Complexity.COMPLEX: 0.90}
            },
            "google": {
                Intent.CODING: {Complexity.SIMPLE: 0.75, Complexity.MEDIUM: 0.80, Complexity.COMPLEX: 0.85},
                Intent.WRITING: {Complexity.SIMPLE: 0.75, Complexity.MEDIUM: 0.80, Complexity.COMPLEX: 0.85},
                Intent.ANALYSIS: {Complexity.SIMPLE: 0.80, Complexity.MEDIUM: 0.85, Complexity.COMPLEX: 0.90},
                Intent.CREATIVE: {Complexity.SIMPLE: 0.75, Complexity.MEDIUM: 0.80, Complexity.COMPLEX: 0.85},
                Intent.CHAT: {Complexity.SIMPLE: 0.75, Complexity.MEDIUM: 0.80, Complexity.COMPLEX: 0.85}
            }
        }
        
        provider_matrix = quality_matrix.get(provider.name, {})
        intent_matrix = provider_matrix.get(classification.intent, {})
        
        return intent_matrix.get(classification.complexity, 0.7)
    
    async def _get_historical_quality(
        self,
        provider: Provider,
        classification: QueryClassification
    ) -> Optional[float]:
        """Get historical quality for similar queries."""
        
        # Query for similar historical queries
        similar_queries = await self.db.queries.find(
            provider=provider.name,
            intent=classification.intent.value,
            domain=classification.domain.value,
            limit=100
        )
        
        if not similar_queries:
            return None
        
        # Calculate average quality rating
        ratings = [q.quality_rating for q in similar_queries if q.quality_rating]
        
        if not ratings:
            return None
        
        return sum(ratings) / len(ratings)
    
    async def _get_reliability(self, provider: Provider) -> float:
        """Get provider reliability score."""
        
        # Get recent performance data
        recent_performance = await self.db.provider_performance.find(
            provider=provider.name,
            limit=1000
        )
        
        if not recent_performance:
            return 0.8  # Default reliability
        
        # Calculate success rate
        successful = sum(1 for p in recent_performance if p.success)
        total = len(recent_performance)
        
        return successful / total if total > 0 else 0.8
```

---

## 3. Cost Optimization Algorithm

### 3.1 Linear Programming for Cost Optimization

```python
from scipy.optimize import linprog

class CostOptimizer:
    """Optimize query routing for minimum cost."""
    
    def optimize(
        self,
        classification: QueryClassification,
        providers: List[Provider],
        user_preferences: UserPreferences
    ) -> CostOptimizationResult:
        """Optimize provider selection for minimum cost."""
        
        # Filter eligible providers
        eligible_providers = [
            p for p in providers
            if self._is_eligible(p, classification, user_preferences)
        ]
        
        if not eligible_providers:
            raise NoEligibleProvider("No eligible providers for this query")
        
        # Extract cost coefficients
        costs = [p.estimate_cost(classification) for p in eligible_providers]
        
        # Extract quality constraints (minimum quality)
        min_quality = self._get_min_quality(classification)
        qualities = [self._get_provider_quality(p, classification) for p in eligible_providers]
        
        # Set up linear programming problem
        # Minimize: sum(cost_i * x_i)
        # Subject to: sum(quality_i * x_i) >= min_quality
        #             sum(x_i) = 1 (select exactly one provider)
        #             x_i >= 0
        
        # Convert to standard form (minimize c^T x)
        c = costs
        
        # Inequality constraints (A_ub x <= b_ub)
        # -sum(quality_i * x_i) <= -min_quality
        A_ub = [[-q for q in qualities]]
        b_ub = [-min_quality]
        
        # Equality constraints (A_eq x = b_eq)
        # sum(x_i) = 1
        A_eq = [[1] * len(eligible_providers)]
        b_eq = [1]
        
        # Bounds (0 <= x_i <= 1)
        bounds = [(0, 1) for _ in eligible_providers]
        
        # Solve
        result = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds)
        
        if result.success:
            # Get selected provider (x_i close to 1)
            selected_idx = result.x.argmax()
            selected_provider = eligible_providers[selected_idx]
            
            return CostOptimizationResult(
                provider=selected_provider,
                cost=costs[selected_idx],
                quality=qualities[selected_idx],
                savings=self._calculate_savings(costs[selected_idx], costs),
                optimization_method="linear_programming"
            )
        else:
            # Fallback to greedy selection
            return self._greedy_selection(classification, eligible_providers)
    
    def _is_eligible(
        self,
        provider: Provider,
        classification: QueryClassification,
        preferences: UserPreferences
    ) -> bool:
        """Check if provider is eligible for optimization."""
        
        # Check budget constraint
        if preferences.monthly_budget:
            estimated_cost = provider.estimate_cost(classification)
            remaining_budget = preferences.monthly_budget - preferences.current_spend
            if estimated_cost > remaining_budget:
                return False
        
        # Check quality constraint
        min_quality = self._get_min_quality(classification)
        provider_quality = self._get_provider_quality(provider, classification)
        if provider_quality < min_quality:
            return False
        
        return True
    
    def _get_min_quality(self, classification: QueryClassification) -> float:
        """Get minimum quality threshold."""
        
        quality_thresholds = {
            QualityLevel.HIGH: 0.8,
            QualityLevel.MEDIUM: 0.6,
            QualityLevel.LOW: 0.4
        }
        
        return quality_thresholds.get(classification.quality_requirement, 0.6)
    
    def _get_provider_quality(
        self,
        provider: Provider,
        classification: QueryClassification
    ) -> float:
        """Get provider quality score."""
        
        # Simplified quality scoring
        base_quality = {
            "openai": 0.9,
            "anthropic": 0.85,
            "google": 0.8
        }.get(provider.name, 0.7)
        
        # Adjust for query complexity
        complexity_factor = {
            Complexity.SIMPLE: 0.9,
            Complexity.MEDIUM: 1.0,
            Complexity.COMPLEX: 1.1
        }.get(classification.complexity, 1.0)
        
        return min(base_quality * complexity_factor, 1.0)
    
    def _calculate_savings(self, selected_cost: float, all_costs: List[float]) -> float:
        """Calculate savings compared to average cost."""
        
        avg_cost = sum(all_costs) / len(all_costs)
        return avg_cost - selected_cost
    
    def _greedy_selection(
        self,
        classification: QueryClassification,
        providers: List[Provider]
    ) -> CostOptimizationResult:
        """Fallback greedy selection."""
        
        # Sort by cost
        providers_by_cost = sorted(
            providers,
            key=lambda p: p.estimate_cost(classification)
        )
        
        # Select cheapest that meets quality requirements
        min_quality = self._get_min_quality(classification)
        
        for provider in providers_by_cost:
            quality = self._get_provider_quality(provider, classification)
            if quality >= min_quality:
                return CostOptimizationResult(
                    provider=provider,
                    cost=provider.estimate_cost(classification),
                    quality=quality,
                    savings=0,
                    optimization_method="greedy"
                )
        
        # If no provider meets quality, select cheapest
        cheapest = providers_by_cost[0]
        return CostOptimizationResult(
            provider=cheapest,
            cost=cheapest.estimate_cost(classification),
            quality=self._get_provider_quality(cheapest, classification),
            savings=0,
            optimization_method="greedy_fallback"
        )
```

---

## 4. Caching Strategies

### 4.1 Semantic Cache

```python
class SemanticCache:
    """Cache queries based on semantic similarity."""
    
    def __init__(self, vector_db: VectorDB, redis: Redis):
        self.vector_db = vector_db
        self.redis = redis
        self.similarity_threshold = 0.95
    
    async def get(self, query: str) -> Optional[CachedResponse]:
        """Get cached response for similar query."""
        
        # Generate query embedding
        embedding = await self._generate_embedding(query)
        
        # Search for similar cached queries
        similar = await self.vector_db.search(
            embedding,
            limit=5,
            threshold=self.similarity_threshold
        )
        
        if similar:
            # Return most similar cached response
            best_match = similar[0]
            
            # Check if cache entry is still valid
            if await self._is_valid(best_match.id):
                return CachedResponse(
                    response=best_match.response,
                    provider=best_match.provider,
                    cost=0,  # No cost for cached responses
                    latency=0.01,  # Near-instant
                    cache_hit=True
                )
        
        return None
    
    async def set(
        self,
        query: str,
        response: str,
        provider: str,
        ttl: int = 3600
    ):
        """Cache query response."""
        
        # Generate query embedding
        embedding = await self._generate_embedding(query)
        
        # Store in vector database
        cache_entry = CacheEntry(
            id=str(uuid4()),
            query=query,
            response=response,
            provider=provider,
            embedding=embedding,
            created_at=datetime.utcnow(),
            ttl=ttl
        )
        
        await self.vector_db.insert(cache_entry)
        
        # Store metadata in Redis for fast lookup
        await self.redis.setex(
            f"cache:{cache_entry.id}",
            ttl,
            json.dumps({
                "response": response,
                "provider": provider,
                "created_at": cache_entry.created_at.isoformat()
            })
        )
    
    async def _generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for text."""
        
        # Use OpenAI embeddings
        response = await openai.Embedding.create(
            model="text-embedding-ada-002",
            input=text
        )
        
        return response["data"][0]["embedding"]
    
    async def _is_valid(self, cache_id: str) -> bool:
        """Check if cache entry is still valid."""
        
        # Check Redis
        exists = await self.redis.exists(f"cache:{cache_id}")
        
        return exists
    
    async def invalidate(self, query: str):
        """Invalidate cache for specific query."""
        
        # Generate embedding
        embedding = await self._generate_embedding(query)
        
        # Find and delete matching cache entries
        similar = await self.vector_db.search(
            embedding,
            limit=10,
            threshold=self.similarity_threshold
        )
        
        for entry in similar:
            await self.vector_db.delete(entry.id)
            await self.redis.delete(f"cache:{entry.id}")
```

---

## 5. Rate Limiting

### 5.1 Token Bucket Rate Limiter

```python
class TokenBucketRateLimiter:
    """Token bucket rate limiter."""
    
    def __init__(self, redis: Redis):
        self.redis = redis
    
    async def check_rate_limit(
        self,
        key: str,
        max_tokens: int,
        refill_rate: float
    ) -> RateLimitResult:
        """Check if request is within rate limit."""
        
        now = time.time()
        
        # Get current bucket state
        bucket = await self.redis.get(f"ratelimit:{key}")
        
        if bucket:
            bucket = json.loads(bucket)
            last_refill = bucket["last_refill"]
            tokens = bucket["tokens"]
            
            # Calculate tokens to add since last refill
            elapsed = now - last_refill
            tokens_to_add = elapsed * refill_rate
            
            # Update tokens
            tokens = min(tokens + tokens_to_add, max_tokens)
        else:
            tokens = max_tokens
            last_refill = now
        
        # Check if request can be served
        if tokens >= 1:
            # Consume token
            tokens -= 1
            
            # Save updated bucket
            await self.redis.setex(
                f"ratelimit:{key}",
                3600,  # 1 hour TTL
                json.dumps({
                    "tokens": tokens,
                    "last_refill": now
                })
            )
            
            return RateLimitResult(
                allowed=True,
                remaining_tokens=int(tokens),
                reset_time=now + (max_tokens - tokens) / refill_rate
            )
        else:
            # Request denied
            return RateLimitResult(
                allowed=False,
                remaining_tokens=0,
                reset_time=now + (1 - tokens) / refill_rate
            )
    
    async def get_usage(self, key: str) -> RateLimitUsage:
        """Get current usage for a key."""
        
        bucket = await self.redis.get(f"ratelimit:{key}")
        
        if bucket:
            bucket = json.loads(bucket)
            return RateLimitUsage(
                tokens_used=int(bucket["tokens"]),
                last_refill=datetime.fromtimestamp(bucket["last_refill"])
            )
        
        return RateLimitUsage(tokens_used=0, last_refill=None)
```

---

## 6. Error Handling & Fallbacks

### 6.1 Circuit Breaker Pattern

```python
class CircuitBreaker:
    """Circuit breaker for provider failures."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = None
    
    async def call(self, func, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
            else:
                raise CircuitBreakerOpen("Circuit breaker is open")
        
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise
    
    def _on_success(self):
        """Handle successful call."""
        
        self.failure_count = 0
        
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.CLOSED
    
    def _on_failure(self):
        """Handle failed call."""
        
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
    
    def _should_attempt_reset(self) -> bool:
        """Check if we should attempt to reset circuit breaker."""
        
        if self.last_failure_time is None:
            return True
        
        elapsed = time.time() - self.last_failure_time
        return elapsed >= self.recovery_timeout
```

### 6.2 Fallback Strategy

```python
class FallbackStrategy:
    """Handle provider failures with fallbacks."""
    
    def __init__(self, providers: List[Provider]):
        self.providers = providers
        self.circuit_breakers = {
            provider.name: CircuitBreaker()
            for provider in providers
        }
    
    async def execute_with_fallback(
        self,
        classification: QueryClassification,
        primary_provider: Provider
    ) -> QueryResponse:
        """Execute query with fallback to alternative providers."""
        
        # Try primary provider
        circuit_breaker = self.circuit_breakers[primary_provider.name]
        
        try:
            response = await circuit_breaker.call(
                primary_provider.execute,
                classification
            )
            return response
        except (ProviderError, CircuitBreakerOpen) as e:
            logger.warning(f"Primary provider failed: {e}")
        
        # Try fallback providers
        for provider in self.providers:
            if provider.name == primary_provider.name:
                continue
            
            circuit_breaker = self.circuit_breakers[provider.name]
            
            try:
                response = await circuit_breaker.call(
                    provider.execute,
                    classification
                )
                
                # Log fallback usage
                await self._log_fallback(
                    primary_provider,
                    provider,
                    classification,
                    e
                )
                
                return response
            except (ProviderError, CircuitBreakerOpen) as fallback_error:
                logger.warning(f"Fallback provider failed: {fallback_error}")
                continue
        
        # All providers failed
        raise AllProvidersFailed("All providers failed to respond")
    
    async def _log_fallback(
        self,
        primary: Provider,
        fallback: Provider,
        classification: QueryClassification,
        error: Exception
    ):
        """Log fallback usage for analytics."""
        
        fallback_log = FallbackLog(
            id=str(uuid4()),
            primary_provider=primary.name,
            fallback_provider=fallback.name,
            query_intent=classification.intent.value,
            error_message=str(error),
            timestamp=datetime.utcnow()
        )
        
        await self.db.fallback_logs.insert(fallback_log)
```

---

*Document version 1.0 — July 2026*
