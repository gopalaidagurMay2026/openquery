# AI Query Router — Micro-Architecture V1

> **Date:** July 2026
> **Version:** 1.0
> **Status:** Planning

---

## 1. Query Router Component

### 1.1 Purpose

The Query Router analyzes incoming queries and selects the optimal AI provider based on quality, cost, and user preferences.

### 1.2 Query Analysis Pipeline

```
┌─────────────────────────────────────────────────────────────────┐
│                    QUERY ANALYSIS PIPELINE                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  INPUT: Raw query (text, image, document)                        │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  STEP 1: PREPROCESSING                                   │    │
│  │  • Extract text from images (OCR)                        │    │
│  │  • Extract text from documents (parsing)                 │    │
│  │  • Normalize text (lowercase, remove special chars)      │    │
│  │  • Detect language                                       │    │
│  │  • Calculate token count                                 │    │
│  └─────────────────────────────────────────────────────────┘    │
│                            │                                     │
│                            ▼                                     │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  STEP 2: INTENT CLASSIFICATION                           │    │
│  │  • Query type: coding, writing, analysis, chat, etc.     │    │
│  │  • Task complexity: simple, medium, complex              │    │
│  │  • Domain: technical, creative, business, personal       │    │
│  │  • Urgency: immediate, standard, batch                   │    │
│  └─────────────────────────────────────────────────────────┘    │
│                            │                                     │
│                            ▼                                     │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  STEP 3: REQUIREMENTS EXTRACTION                         │    │
│  │  • Quality requirements: high, medium, low               │    │
│  │  • Latency requirements: fast, standard, flexible        │    │
│  │  • Privacy requirements: public, sensitive, confidential │    │
│  │  • Output format: text, code, JSON, markdown             │    │
│  └─────────────────────────────────────────────────────────┘    │
│                            │                                     │
│                            ▼                                     │
│  OUTPUT: QueryProfile object                                     │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### 1.3 Query Profile Schema

```python
class QueryProfile:
    """Complete analysis of an incoming query."""
    
    # Input
    raw_query: str
    query_type: QueryType  # TEXT, IMAGE, DOCUMENT, VOICE
    user_id: str
    timestamp: datetime
    
    # Preprocessing
    extracted_text: str
    language: str
    token_count: int
    
    # Intent Classification
    intent: Intent  # CODING, WRITING, ANALYSIS, CHAT, CREATIVE, OTHER
    complexity: Complexity  # SIMPLE, MEDIUM, COMPLEX
    domain: Domain  # TECHNICAL, CREATIVE, BUSINESS, PERSONAL
    urgency: Urgency  # IMMEDIATE, STANDARD, BATCH
    
    # Requirements
    quality_requirement: QualityLevel  # HIGH, MEDIUM, LOW
    latency_requirement: LatencyLevel  # FAST, STANDARD, FLEXIBLE
    privacy_requirement: PrivacyLevel  # PUBLIC, SENSITIVE, CONFIDENTIAL
    output_format: OutputFormat  # TEXT, CODE, JSON, MARKDOWN
    
    # Metadata
    estimated_tokens: int
    estimated_cost: float
    estimated_latency: float
```

### 1.4 Intent Classification Algorithm

```python
class IntentClassifier:
    """Classify query intent using NLP and rules."""
    
    def classify(self, query: str) -> Intent:
        """Classify query intent."""
        
        # Rule-based classification (fast, deterministic)
        if self._is_code_query(query):
            return Intent.CODING
        elif self._is_writing_query(query):
            return Intent.WRITING
        elif self._is_analysis_query(query):
            return Intent.ANALYSIS
        elif self._is_creative_query(query):
            return Intent.CREATIVE
        elif self._is_chat_query(query):
            return Intent.CHAT
        else:
            return Intent.OTHER
    
    def _is_code_query(self, query: str) -> bool:
        """Check if query is code-related."""
        code_keywords = [
            "code", "function", "class", "debug", "error",
            "implement", "algorithm", "syntax", "programming",
            "python", "javascript", "java", "sql", "html", "css"
        ]
        return any(keyword in query.lower() for keyword in code_keywords)
    
    def _is_writing_query(self, query: str) -> bool:
        """Check if query is writing-related."""
        writing_keywords = [
            "write", "essay", "article", "blog", "content",
            "copy", "text", "paragraph", "story", "draft"
        ]
        return any(keyword in query.lower() for keyword in writing_keywords)
    
    def _is_analysis_query(self, query: str) -> bool:
        """Check if query is analysis-related."""
        analysis_keywords = [
            "analyze", "compare", "evaluate", "explain",
            "summarize", "review", "assess", "calculate"
        ]
        return any(keyword in query.lower() for keyword in analysis_keywords)
    
    def _is_creative_query(self, query: str) -> bool:
        """Check if query is creative-related."""
        creative_keywords = [
            "create", "design", "brainstorm", "imagine",
            "generate", "invent", "compose", "draw"
        ]
        return any(keyword in query.lower() for keyword in creative_keywords)
    
    def _is_chat_query(self, query: str) -> bool:
        """Check if query is chat-related."""
        chat_keywords = [
            "hello", "hi", "hey", "how are you",
            "what's up", "tell me", "what is"
        ]
        return any(keyword in query.lower() for keyword in chat_keywords)
```

### 1.5 Complexity Scoring

```python
class ComplexityScorer:
    """Score query complexity based on multiple factors."""
    
    def score(self, profile: QueryProfile) -> float:
        """Score complexity from 0.0 (simple) to 1.0 (complex)."""
        
        score = 0.0
        
        # Token count factor
        if profile.token_count > 1000:
            score += 0.3
        elif profile.token_count > 500:
            score += 0.2
        elif profile.token_count > 100:
            score += 0.1
        
        # Intent factor
        intent_scores = {
            Intent.CODING: 0.3,
            Intent.ANALYSIS: 0.3,
            Intent.WRITING: 0.2,
            Intent.CREATIVE: 0.2,
            Intent.CHAT: 0.1,
            Intent.OTHER: 0.1
        }
        score += intent_scores.get(profile.intent, 0.1)
        
        # Domain factor
        domain_scores = {
            Domain.TECHNICAL: 0.2,
            Domain.BUSINESS: 0.15,
            Domain.CREATIVE: 0.1,
            Domain.PERSONAL: 0.05
        }
        score += domain_scores.get(profile.domain, 0.1)
        
        # Complexity indicators
        if self._has_complexity_indicators(profile.raw_query):
            score += 0.2
        
        return min(score, 1.0)
    
    def _has_complexity_indicators(self, query: str) -> bool:
        """Check for complexity indicators in query."""
        complexity_phrases = [
            "step by step", "in detail", "comprehensive",
            "multiple parts", "first...then...finally",
            "compare and contrast", "pros and cons"
        ]
        return any(phrase in query.lower() for phrase in complexity_phrases)
```

---

## 2. Provider Adapter Layer

### 2.1 Purpose

Translate queries to provider-specific formats and handle API communication.

### 2.2 Provider Registry

```python
class ProviderRegistry:
    """Registry of all available AI providers."""
    
    def __init__(self):
        self.providers = {
            "openai": OpenAIProvider(),
            "anthropic": AnthropicProvider(),
            "google": GoogleProvider(),
            "open_source": OpenSourceProvider()
        }
    
    def get_provider(self, name: str) -> Provider:
        """Get provider by name."""
        return self.providers.get(name)
    
    def get_all_providers(self) -> List[Provider]:
        """Get all available providers."""
        return list(self.providers.values())
    
    def get_providers_for_query(self, profile: QueryProfile) -> List[Provider]:
        """Get providers that can handle this query."""
        return [
            p for p in self.providers.values()
            if p.can_handle(profile)
        ]
```

### 2.3 Provider Interface

```python
class Provider(ABC):
    """Abstract base class for AI providers."""
    
    @abstractmethod
    def can_handle(self, profile: QueryProfile) -> bool:
        """Check if provider can handle this query."""
        pass
    
    @abstractmethod
    def estimate_cost(self, profile: QueryProfile) -> float:
        """Estimate cost for this query."""
        pass
    
    @abstractmethod
    def estimate_latency(self, profile: QueryProfile) -> float:
        """Estimate latency for this query."""
        pass
    
    @abstractmethod
    async def execute(self, profile: QueryProfile) -> ProviderResponse:
        """Execute query and return response."""
        pass
    
    @abstractmethod
    def get_capabilities(self) -> ProviderCapabilities:
        """Get provider capabilities."""
        pass
```

### 2.4 OpenAI Provider Implementation

```python
class OpenAIProvider(Provider):
    """OpenAI API provider."""
    
    def __init__(self):
        self.client = OpenAI()
        self.models = {
            "gpt-4o": {"cost_per_1k": 0.005, "max_tokens": 128000},
            "gpt-4o-mini": {"cost_per_1k": 0.00015, "max_tokens": 128000},
            "gpt-4-turbo": {"cost_per_1k": 0.01, "max_tokens": 128000}
        }
    
    def can_handle(self, profile: QueryProfile) -> bool:
        """OpenAI can handle all query types."""
        return True
    
    def estimate_cost(self, profile: QueryProfile) -> float:
        """Estimate cost based on model and tokens."""
        model = self._select_model(profile)
        cost_per_1k = self.models[model]["cost_per_1k"]
        return (profile.token_count / 1000) * cost_per_1k
    
    def estimate_latency(self, profile: QueryProfile) -> float:
        """Estimate latency in seconds."""
        # Base latency + token factor
        base_latency = 1.0
        token_factor = profile.token_count / 10000
        return base_latency + token_factor
    
    async def execute(self, profile: QueryProfile) -> ProviderResponse:
        """Execute query via OpenAI API."""
        model = self._select_model(profile)
        
        start_time = time.time()
        response = await self.client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": profile.extracted_text}],
            max_tokens=4096,
            temperature=0.7
        )
        latency = time.time() - start_time
        
        return ProviderResponse(
            provider="openai",
            model=model,
            content=response.choices[0].message.content,
            tokens_used=response.usage.total_tokens,
            latency=latency,
            cost=self.estimate_cost(profile)
        )
    
    def _select_model(self, profile: QueryProfile) -> str:
        """Select best model for this query."""
        if profile.complexity == Complexity.COMPLEX:
            return "gpt-4o"
        elif profile.complexity == Complexity.MEDIUM:
            return "gpt-4o"
        else:
            return "gpt-4o-mini"
```

### 2.5 Anthropic Provider Implementation

```python
class AnthropicProvider(Provider):
    """Anthropic API provider."""
    
    def __init__(self):
        self.client = anthropic.Anthropic()
        self.models = {
            "claude-3-5-sonnet": {"cost_per_1k": 0.003, "max_tokens": 200000},
            "claude-3-haiku": {"cost_per_1k": 0.00025, "max_tokens": 200000}
        }
    
    def can_handle(self, profile: QueryProfile) -> bool:
        """Anthropic can handle most query types."""
        return profile.query_type in [QueryType.TEXT, QueryType.IMAGE]
    
    def estimate_cost(self, profile: QueryProfile) -> float:
        """Estimate cost based on model and tokens."""
        model = self._select_model(profile)
        cost_per_1k = self.models[model]["cost_per_1k"]
        return (profile.token_count / 1000) * cost_per_1k
    
    def estimate_latency(self, profile: QueryProfile) -> float:
        """Estimate latency in seconds."""
        base_latency = 1.5
        token_factor = profile.token_count / 10000
        return base_latency + token_factor
    
    async def execute(self, profile: QueryProfile) -> ProviderResponse:
        """Execute query via Anthropic API."""
        model = self._select_model(profile)
        
        start_time = time.time()
        response = await self.client.messages.create(
            model=model,
            max_tokens=4096,
            messages=[{"role": "user", "content": profile.extracted_text}]
        )
        latency = time.time() - start_time
        
        return ProviderResponse(
            provider="anthropic",
            model=model,
            content=response.content[0].text,
            tokens_used=response.usage.input_tokens + response.usage.output_tokens,
            latency=latency,
            cost=self.estimate_cost(profile)
        )
    
    def _select_model(self, profile: QueryProfile) -> str:
        """Select best model for this query."""
        if profile.complexity == Complexity.COMPLEX:
            return "claude-3-5-sonnet"
        else:
            return "claude-3-haiku"
```

### 2.6 Google Provider Implementation

```python
class GoogleProvider(Provider):
    """Google AI API provider."""
    
    def __init__(self):
        self.client = genai.GenerativeModel("gemini-1.5-pro")
        self.models = {
            "gemini-1.5-pro": {"cost_per_1k": 0.007, "max_tokens": 1000000},
            "gemini-1.5-flash": {"cost_per_1k": 0.000075, "max_tokens": 1000000}
        }
    
    def can_handle(self, profile: QueryProfile) -> bool:
        """Google can handle all query types including multimodal."""
        return True
    
    def estimate_cost(self, profile: QueryProfile) -> float:
        """Estimate cost based on model and tokens."""
        model = self._select_model(profile)
        cost_per_1k = self.models[model]["cost_per_1k"]
        return (profile.token_count / 1000) * cost_per_1k
    
    def estimate_latency(self, profile: QueryProfile) -> float:
        """Estimate latency in seconds."""
        base_latency = 2.0
        token_factor = profile.token_count / 10000
        return base_latency + token_factor
    
    async def execute(self, profile: QueryProfile) -> ProviderResponse:
        """Execute query via Google AI API."""
        model = self._select_model(profile)
        
        start_time = time.time()
        response = await self.client.generate_content(profile.extracted_text)
        latency = time.time() - start_time
        
        return ProviderResponse(
            provider="google",
            model=model,
            content=response.text,
            tokens_used=response.usage_metadata.total_token_count,
            latency=latency,
            cost=self.estimate_cost(profile)
        )
    
    def _select_model(self, profile: QueryProfile) -> str:
        """Select best model for this query."""
        if profile.complexity == Complexity.COMPLEX:
            return "gemini-1.5-pro"
        else:
            return "gemini-1.5-flash"
```

---

## 3. Cost Optimizer

### 3.1 Purpose

Select the provider that minimizes cost while meeting quality requirements.

### 3.2 Cost Optimization Algorithm

```python
class CostOptimizer:
    """Optimize query routing for cost."""
    
    def __init__(self, quality_scorer: QualityScorer):
        self.quality_scorer = quality_scorer
    
    def optimize(
        self,
        profile: QueryProfile,
        providers: List[Provider],
        user_preferences: UserPreferences
    ) -> RoutingDecision:
        """Select optimal provider for cost optimization."""
        
        candidates = []
        
        for provider in providers:
            # Check if provider can handle query
            if not provider.can_handle(profile):
                continue
            
            # Check if provider meets quality requirements
            quality_score = self.quality_scorer.score(profile, provider)
            if not self._meets_quality_requirements(quality_score, profile):
                continue
            
            # Calculate cost
            cost = provider.estimate_cost(profile)
            
            # Apply user budget constraints
            if not self._within_budget(cost, user_preferences):
                continue
            
            # Calculate overall score
            overall_score = self._calculate_score(cost, quality_score)
            
            candidates.append(RoutingCandidate(
                provider=provider,
                cost=cost,
                quality_score=quality_score,
                overall_score=overall_score
            ))
        
        # Sort by overall score (lower is better)
        candidates.sort(key=lambda c: c.overall_score)
        
        if candidates:
            best = candidates[0]
            return RoutingDecision(
                provider=best.provider,
                rationale=f"Lowest cost ({best.cost:.4f}) with acceptable quality ({best.quality_score:.2f})",
                estimated_cost=best.cost,
                estimated_quality=best.quality_score
            )
        
        # Fallback to cheapest provider
        return self._fallback_decision(profile, providers)
    
    def _meets_quality_requirements(
        self,
        quality_score: float,
        profile: QueryProfile
    ) -> bool:
        """Check if quality score meets requirements."""
        quality_thresholds = {
            QualityLevel.HIGH: 0.8,
            QualityLevel.MEDIUM: 0.6,
            QualityLevel.LOW: 0.4
        }
        threshold = quality_thresholds.get(profile.quality_requirement, 0.6)
        return quality_score >= threshold
    
    def _within_budget(
        self,
        cost: float,
        preferences: UserPreferences
    ) -> bool:
        """Check if cost is within user budget."""
        if preferences.monthly_budget is None:
            return True
        
        remaining_budget = preferences.monthly_budget - preferences.current_spend
        return cost <= remaining_budget
    
    def _calculate_score(self, cost: float, quality: float) -> float:
        """Calculate overall score (lower is better)."""
        # Weighted combination: 60% cost, 40% quality
        # Normalize cost to 0-1 range (assuming max $0.10 per query)
        normalized_cost = min(cost / 0.10, 1.0)
        # Invert quality (higher quality = lower score)
        inverted_quality = 1.0 - quality
        
        return (0.6 * normalized_cost) + (0.4 * inverted_quality)
    
    def _fallback_decision(
        self,
        profile: QueryProfile,
        providers: List[Provider]
    ) -> RoutingDecision:
        """Fallback to cheapest available provider."""
        cheapest = min(providers, key=lambda p: p.estimate_cost(profile))
        return RoutingDecision(
            provider=cheapest,
            rationale="Fallback: cheapest available provider",
            estimated_cost=cheapest.estimate_cost(profile),
            estimated_quality=0.5
        )
```

### 3.3 Quality Scorer

```python
class QualityScorer:
    """Score provider quality for specific queries."""
    
    def __init__(self):
        # Historical quality data (learned from feedback)
        self.quality_history = defaultdict(lambda: defaultdict(list))
    
    def score(self, profile: QueryProfile, provider: Provider) -> float:
        """Score provider quality for this query."""
        
        # Base quality from provider capabilities
        base_score = self._get_base_quality(profile, provider)
        
        # Historical performance for similar queries
        historical_score = self._get_historical_score(profile, provider)
        
        # Provider reliability
        reliability_score = self._get_reliability_score(provider)
        
        # Weighted combination
        if historical_score is not None:
            return (
                0.3 * base_score +
                0.5 * historical_score +
                0.2 * reliability_score
            )
        else:
            return (
                0.5 * base_score +
                0.5 * reliability_score
            )
    
    def _get_base_quality(
        self,
        profile: QueryProfile,
        provider: Provider
    ) -> float:
        """Get base quality score for provider."""
        # Provider quality ratings by intent
        quality_ratings = {
            "openai": {
                Intent.CODING: 0.9,
                Intent.WRITING: 0.85,
                Intent.ANALYSIS: 0.8,
                Intent.CREATIVE: 0.85,
                Intent.CHAT: 0.8
            },
            "anthropic": {
                Intent.CODING: 0.85,
                Intent.WRITING: 0.9,
                Intent.ANALYSIS: 0.9,
                Intent.CREATIVE: 0.8,
                Intent.CHAT: 0.85
            },
            "google": {
                Intent.CODING: 0.8,
                Intent.WRITING: 0.8,
                Intent.ANALYSIS: 0.85,
                Intent.CREATIVE: 0.8,
                Intent.CHAT: 0.8
            }
        }
        
        provider_ratings = quality_ratings.get(provider.name, {})
        return provider_ratings.get(profile.intent, 0.7)
    
    def _get_historical_score(
        self,
        profile: QueryProfile,
        provider: Provider
    ) -> Optional[float]:
        """Get historical quality score for similar queries."""
        key = f"{profile.intent.value}_{profile.domain.value}"
        history = self.quality_history[provider.name][key]
        
        if not history:
            return None
        
        # Return average of last 100 scores
        return sum(history[-100:]) / len(history[-100:])
    
    def _get_reliability_score(self, provider: Provider) -> float:
        """Get provider reliability score."""
        # Simulated reliability scores
        reliability = {
            "openai": 0.95,
            "anthropic": 0.93,
            "google": 0.92
        }
        return reliability.get(provider.name, 0.8)
    
    def update_score(
        self,
        profile: QueryProfile,
        provider: Provider,
        user_rating: float
    ):
        """Update quality score based on user feedback."""
        key = f"{profile.intent.value}_{profile.domain.value}"
        self.quality_history[provider.name][key].append(user_rating)
        
        # Keep only last 1000 scores per provider/intent
        if len(self.quality_history[provider.name][key]) > 1000:
            self.quality_history[provider.name][key] = \
                self.quality_history[provider.name][key][-1000:]
```

---

## 4. User Management

### 4.1 User Schema

```python
class User:
    """User account."""
    
    id: str  # UUID
    email: str
    name: str
    avatar_url: Optional[str]
    
    # Auth
    auth_provider: str  # "clerk"
    auth_id: str  # Clerk user ID
    
    # Subscription
    subscription_tier: SubscriptionTier  # FREE, PRO, ENTERPRISE
    subscription_status: SubscriptionStatus  # ACTIVE, CANCELLED, PAST_DUE
    subscription_id: Optional[str]  # Stripe subscription ID
    
    # Preferences
    preferences: UserPreferences
    
    # Usage
    queries_used: int
    queries_limit: int
    monthly_spend: float
    monthly_budget: Optional[float]
    
    # Metadata
    created_at: datetime
    updated_at: datetime
    last_login: datetime


class UserPreferences:
    """User routing preferences."""
    
    # Provider preferences
    preferred_provider: Optional[str]
    blocked_providers: List[str]
    
    # Quality preferences
    quality_priority: QualityPriority  # COST, QUALITY, BALANCED
    
    # Privacy preferences
    data_retention_days: int  # Default: 30
    
    # Notification preferences
    email_notifications: bool
    budget_alerts: bool
```

### 4.2 User Management Service

```python
class UserService:
    """Manage user accounts and preferences."""
    
    def __init__(self, db: Database, clerk: Clerk):
        self.db = db
        self.clerk = clerk
    
    async def create_user(self, clerk_user: ClerkUser) -> User:
        """Create new user from Clerk authentication."""
        
        user = User(
            id=str(uuid4()),
            email=clerk_user.email,
            name=clerk_user.name,
            avatar_url=clerk_user.avatar_url,
            auth_provider="clerk",
            auth_id=clerk_user.id,
            subscription_tier=SubscriptionTier.FREE,
            subscription_status=SubscriptionStatus.ACTIVE,
            preferences=UserPreferences(
                quality_priority=QualityPriority.BALANCED,
                data_retention_days=30,
                email_notifications=True,
                budget_alerts=True
            ),
            queries_used=0,
            queries_limit=50,  # Free tier limit
            monthly_spend=0.0,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        await self.db.users.insert(user)
        return user
    
    async def get_user(self, user_id: str) -> User:
        """Get user by ID."""
        return await self.db.users.get(user_id)
    
    async def update_preferences(
        self,
        user_id: str,
        preferences: UserPreferences
    ) -> User:
        """Update user preferences."""
        user = await self.get_user(user_id)
        user.preferences = preferences
        user.updated_at = datetime.utcnow()
        await self.db.users.update(user)
        return user
    
    async def check_usage_limit(self, user_id: str) -> bool:
        """Check if user has remaining queries."""
        user = await self.get_user(user_id)
        return user.queries_used < user.queries_limit
    
    async def increment_usage(self, user_id: str, cost: float):
        """Increment user usage counters."""
        user = await self.get_user(user_id)
        user.queries_used += 1
        user.monthly_spend += cost
        user.updated_at = datetime.utcnow()
        await self.db.users.update(user)
        
        # Check budget alerts
        if user.preferences.budget_alerts:
            await self._check_budget_alerts(user)
    
    async def _check_budget_alerts(self, user: User):
        """Check and send budget alerts."""
        if user.monthly_budget is None:
            return
        
        usage_percent = user.monthly_spend / user.monthly_budget
        
        if usage_percent >= 1.0:
            await self._send_alert(user, "Budget exceeded")
        elif usage_percent >= 0.8:
            await self._send_alert(user, "Budget 80% used")
```

---

## 5. Billing & Payments

### 5.1 Subscription Tiers

```python
class SubscriptionTier(Enum):
    """Subscription tier definitions."""
    
    FREE = {
        "name": "Free",
        "price": 0,
        "queries_per_month": 50,
        "features": [
            "Basic routing",
            "Text queries only",
            "Standard response time",
            "Community support"
        ]
    }
    
    PRO = {
        "name": "Pro",
        "price": 19.99,
        "queries_per_month": -1,  # Unlimited
        "features": [
            "Advanced routing",
            "Multi-modal queries",
            "Priority response time",
            "Email support",
            "Usage analytics",
            "Custom preferences"
        ]
    }
    
    ENTERPRISE = {
        "name": "Enterprise",
        "price": 199.99,
        "queries_per_month": -1,  # Unlimited
        "features": [
            "Everything in Pro",
            "SSO authentication",
            "Audit logs",
            "Dedicated support",
            "Custom integrations",
            "SLA guarantee",
            "Team management"
        ]
    }
```

### 5.2 Billing Service

```python
class BillingService:
    """Handle billing and payments via Stripe."""
    
    def __init__(self, stripe: Stripe, db: Database):
        self.stripe = stripe
        self.db = db
    
    async def create_checkout_session(
        self,
        user: User,
        tier: SubscriptionTier
    ) -> CheckoutSession:
        """Create Stripe checkout session for subscription."""
        
        # Get or create Stripe customer
        customer_id = await self._get_or_create_customer(user)
        
        # Create checkout session
        session = await self.stripe.checkout.sessions.create(
            customer=customer_id,
            payment_method_types=["card"],
            line_items=[{
                "price": self._get_price_id(tier),
                "quantity": 1
            }],
            mode="subscription",
            success_url=f"{settings.FRONTEND_URL}/billing/success",
            cancel_url=f"{settings.FRONTEND_URL}/billing/cancel",
            metadata={"user_id": user.id}
        )
        
        return session
    
    async def handle_webhook(self, event: StripeEvent):
        """Handle Stripe webhook events."""
        
        if event.type == "checkout.session.completed":
            await self._handle_checkout_completed(event.data.object)
        elif event.type == "customer.subscription.updated":
            await self._handle_subscription_updated(event.data.object)
        elif event.type == "customer.subscription.deleted":
            await self._handle_subscription_deleted(event.data.object)
        elif event.type == "invoice.paid":
            await self._handle_invoice_paid(event.data.object)
        elif event.type == "invoice.payment_failed":
            await self._handle_invoice_payment_failed(event.data.object)
    
    async def _handle_checkout_completed(self, session: CheckoutSession):
        """Handle successful checkout."""
        user_id = session.metadata.user_id
        subscription_id = session.subscription
        
        # Update user subscription
        user = await self.db.users.get(user_id)
        user.subscription_id = subscription_id
        user.subscription_status = SubscriptionStatus.ACTIVE
        user.subscription_tier = self._determine_tier(session)
        user.queries_limit = -1  # Unlimited for paid tiers
        await self.db.users.update(user)
        
        # Send confirmation email
        await self._send_subscription_confirmation(user)
    
    async def cancel_subscription(self, user: User):
        """Cancel user subscription."""
        
        if not user.subscription_id:
            raise ValueError("No active subscription")
        
        # Cancel at period end
        await self.stripe.subscriptions.update(
            user.subscription_id,
            cancel_at_period_end=True
        )
        
        # Update user status
        user.subscription_status = SubscriptionStatus.CANCELLED
        await self.db.users.update(user)
        
        # Send cancellation email
        await self._send_cancellation_confirmation(user)
    
    async def calculate_query_cost(
        self,
        profile: QueryProfile,
        provider: Provider
    ) -> float:
        """Calculate cost for a query."""
        
        # Get provider pricing
        pricing = provider.get_pricing()
        
        # Calculate based on tokens
        input_tokens = profile.token_count
        output_tokens = 1000  # Estimated
        
        input_cost = (input_tokens / 1000) * pricing["input_per_1k"]
        output_cost = (output_tokens / 1000) * pricing["output_per_1k"]
        
        return input_cost + output_cost
```

---

## 6. Database Schema

### 6.1 Core Tables

```sql
-- Users table
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    avatar_url TEXT,
    auth_provider VARCHAR(50) NOT NULL,
    auth_id VARCHAR(255) NOT NULL,
    subscription_tier VARCHAR(50) DEFAULT 'FREE',
    subscription_status VARCHAR(50) DEFAULT 'ACTIVE',
    subscription_id VARCHAR(255),
    preferences JSONB DEFAULT '{}',
    queries_used INTEGER DEFAULT 0,
    queries_limit INTEGER DEFAULT 50,
    monthly_spend DECIMAL(10,4) DEFAULT 0,
    monthly_budget DECIMAL(10,4),
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    last_login TIMESTAMP
);

-- Queries table
CREATE TABLE queries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    query_type VARCHAR(50) NOT NULL,
    raw_query TEXT NOT NULL,
    extracted_text TEXT,
    language VARCHAR(10),
    intent VARCHAR(50),
    complexity VARCHAR(50),
    domain VARCHAR(50),
    provider VARCHAR(50),
    model VARCHAR(100),
    tokens_used INTEGER,
    cost DECIMAL(10,6),
    latency_ms INTEGER,
    response TEXT,
    quality_rating INTEGER,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Subscriptions table
CREATE TABLE subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    stripe_subscription_id VARCHAR(255) UNIQUE,
    tier VARCHAR(50) NOT NULL,
    status VARCHAR(50) NOT NULL,
    current_period_start TIMESTAMP,
    current_period_end TIMESTAMP,
    cancel_at_period_end BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Invoices table
CREATE TABLE invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    stripe_invoice_id VARCHAR(255) UNIQUE,
    amount DECIMAL(10,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    status VARCHAR(50) NOT NULL,
    billing_reason VARCHAR(50),
    invoice_pdf TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Provider performance table
CREATE TABLE provider_performance (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider VARCHAR(50) NOT NULL,
    model VARCHAR(100) NOT NULL,
    intent VARCHAR(50),
    domain VARCHAR(50),
    avg_latency_ms INTEGER,
    avg_cost DECIMAL(10,6),
    avg_quality_score DECIMAL(3,2),
    total_queries INTEGER,
    success_rate DECIMAL(3,2),
    last_updated TIMESTAMP DEFAULT NOW()
);

-- User feedback table
CREATE TABLE user_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    query_id UUID REFERENCES queries(id),
    user_id UUID REFERENCES users(id),
    rating INTEGER CHECK (rating IN (-1, 1)),
    comment TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
```

---

*Document version 1.0 — July 2026*
