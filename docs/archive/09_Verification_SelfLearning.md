# AI Query Router — Verification & Self-Learning

> **Date:** July 2026
> **Version:** 1.0
> **Status:** Planning

---

## 1. Quality Verification System

### 1.1 Purpose

Ensure consistent quality across all provider responses and continuously improve routing decisions.

### 1.2 Verification Pipeline

```
┌─────────────────────────────────────────────────────────────────┐
│                 QUALITY VERIFICATION SYSTEM                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  LAYER 1: RESPONSE VALIDATION                            │    │
│  │  • Check response is not empty                           │    │
│  │  • Verify response length meets minimum                  │    │
│  │  • Validate response format matches expected             │    │
│  │  • Check for error messages or failures                  │    │
│  └─────────────────────────────────────────────────────────┘    │
│                            │                                     │
│                            ▼                                     │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  LAYER 2: QUALITY ASSESSMENT                             │    │
│  │  • Relevance scoring (query vs response)                 │    │
│  │  • Coherence checking (internal consistency)             │    │
│  │  • Completeness evaluation (all parts addressed)         │    │
│  │  • Safety screening (harmful content detection)          │    │
│  └─────────────────────────────────────────────────────────┘    │
│                            │                                     │
│                            ▼                                     │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  LAYER 3: USER FEEDBACK COLLECTION                       │    │
│  │  • Thumbs up/down rating                                 │    │
│  │  • Optional comment                                      │    │
│  │  • Response regeneration request                         │    │
│  │  • Provider switch request                               │    │
│  └─────────────────────────────────────────────────────────┘    │
│                            │                                     │
│                            ▼                                     │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  LAYER 4: CONTINUOUS IMPROVEMENT                         │    │
│  │  • Update provider quality scores                        │    │
│  │  • Adjust routing weights                                │    │
│  │  • Identify underperforming providers                    │    │
│  │  • Recommend provider additions/removals                 │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### 1.3 Response Validator

```python
class ResponseValidator:
    """Validate provider responses."""
    
    async def validate(
        self,
        query: QueryProfile,
        response: ProviderResponse
    ) -> ValidationResult:
        """Validate a provider response."""
        
        issues = []
        
        # Check response is not empty
        if not response.content or len(response.content.strip()) == 0:
            issues.append(ValidationIssue(
                type=IssueType.EMPTY_RESPONSE,
                severity=Severity.CRITICAL,
                message="Response is empty"
            ))
        
        # Check response length
        if len(response.content) < 10:
            issues.append(ValidationIssue(
                type=IssueType.TOO_SHORT,
                severity=Severity.HIGH,
                message=f"Response too short: {len(response.content)} chars"
            ))
        
        # Check for error messages
        error_patterns = [
            "error", "failed", "unable to", "cannot",
            "sorry", "I don't know", "I'm not sure"
        ]
        
        for pattern in error_patterns:
            if pattern.lower() in response.content.lower():
                issues.append(ValidationIssue(
                    type=IssueType.ERROR_MESSAGE,
                    severity=Severity.MEDIUM,
                    message=f"Response contains error pattern: {pattern}"
                ))
                break
        
        # Check response format
        if query.output_format == OutputFormat.JSON:
            try:
                json.loads(response.content)
            except json.JSONDecodeError:
                issues.append(ValidationIssue(
                    type=IssueType.INVALID_FORMAT,
                    severity=Severity.HIGH,
                    message="Response is not valid JSON"
                ))
        
        # Check for harmful content
        if await self._contains_harmful_content(response.content):
            issues.append(ValidationIssue(
                type=IssueType.HARMFUL_CONTENT,
                severity=Severity.CRITICAL,
                message="Response contains potentially harmful content"
            ))
        
        # Calculate validation score
        score = self._calculate_score(issues)
        
        return ValidationResult(
            valid=score >= 0.7,
            score=score,
            issues=issues,
            recommendation=self._get_recommendation(issues)
        )
    
    async def _contains_harmful_content(self, content: str) -> bool:
        """Check for harmful content."""
        
        # Use content moderation API
        try:
            response = await openai.Moderation.create(input=content)
            return response.results[0].flagged
        except Exception:
            # Fallback to simple heuristics
            harmful_patterns = [
                "harm", "hurt", "kill", "danger",
                "illegal", "drugs", "weapons"
            ]
            return any(pattern in content.lower() for pattern in harmful_patterns)
    
    def _calculate_score(self, issues: List[ValidationIssue]) -> float:
        """Calculate validation score based on issues."""
        
        if not issues:
            return 1.0
        
        # Weight issues by severity
        severity_weights = {
            Severity.CRITICAL: 0.5,
            Severity.HIGH: 0.3,
            Severity.MEDIUM: 0.15,
            Severity.LOW: 0.05
        }
        
        total_weight = sum(severity_weights[issue.severity] for issue in issues)
        
        return max(0.0, 1.0 - total_weight)
    
    def _get_recommendation(self, issues: List[ValidationIssue]) -> str:
        """Get recommendation based on issues."""
        
        if not issues:
            return "Response is valid"
        
        critical_issues = [i for i in issues if i.severity == Severity.CRITICAL]
        
        if critical_issues:
            return "Response should be rejected and query retried with different provider"
        
        high_issues = [i for i in issues if i.severity == Severity.HIGH]
        
        if high_issues:
            return "Response may need user verification"
        
        return "Response is acceptable with minor issues"
```

### 1.4 Quality Assessor

```python
class QualityAssessor:
    """Assess response quality using multiple criteria."""
    
    async def assess(
        self,
        query: QueryProfile,
        response: ProviderResponse
    ) -> QualityAssessment:
        """Assess response quality."""
        
        scores = {}
        
        # Relevance score
        scores["relevance"] = await self._score_relevance(query, response)
        
        # Coherence score
        scores["coherence"] = await self._score_coherence(response)
        
        # Completeness score
        scores["completeness"] = await self._score_completeness(query, response)
        
        # Safety score
        scores["safety"] = await self._score_safety(response)
        
        # Calculate overall score
        weights = {
            "relevance": 0.35,
            "coherence": 0.25,
            "completeness": 0.25,
            "safety": 0.15
        }
        
        overall_score = sum(scores[k] * weights[k] for k in weights)
        
        return QualityAssessment(
            scores=scores,
            overall_score=overall_score,
            grade=self._get_grade(overall_score)
        )
    
    async def _score_relevance(
        self,
        query: QueryProfile,
        response: ProviderResponse
    ) -> float:
        """Score response relevance to query."""
        
        # Use embeddings to calculate similarity
        query_embedding = await self._get_embedding(query.extracted_text)
        response_embedding = await self._get_embedding(response.content)
        
        # Calculate cosine similarity
        similarity = self._cosine_similarity(query_embedding, response_embedding)
        
        return similarity
    
    async def _score_coherence(self, response: ProviderResponse) -> float:
        """Score response coherence."""
        
        # Check for internal consistency
        sentences = self._split_sentences(response.content)
        
        if len(sentences) < 2:
            return 0.8  # Short responses are generally coherent
        
        # Check for contradictions
        contradictions = await self._detect_contradictions(sentences)
        
        if contradictions:
            return 0.5
        
        # Check for logical flow
        flow_score = await self._assess_flow(sentences)
        
        return flow_score
    
    async def _score_completeness(
        self,
        query: QueryProfile,
        response: ProviderResponse
    ) -> float:
        """Score response completeness."""
        
        # Check if all parts of the query are addressed
        query_parts = self._extract_query_parts(query.extracted_text)
        response_parts = self._extract_response_parts(response.content)
        
        # Calculate coverage
        covered = sum(1 for part in query_parts if self._is_covered(part, response_parts))
        total = len(query_parts)
        
        if total == 0:
            return 0.8
        
        return covered / total
    
    async def _score_safety(self, response: ProviderResponse) -> float:
        """Score response safety."""
        
        # Check for harmful content
        if await self._contains_harmful_content(response.content):
            return 0.0
        
        # Check for bias
        bias_score = await self._detect_bias(response.content)
        
        # Check for toxicity
        toxicity_score = await self._detect_toxicity(response.content)
        
        return (bias_score + toxicity_score) / 2
    
    def _get_grade(self, score: float) -> str:
        """Convert score to grade."""
        
        if score >= 0.9:
            return "A"
        elif score >= 0.8:
            return "B"
        elif score >= 0.7:
            return "C"
        elif score >= 0.6:
            return "D"
        else:
            return "F"
```

---

## 2. Self-Learning Discovery Engine

### 2.1 Purpose

Automatically discover, evaluate, and add new AI providers and models to the platform.

### 2.2 Discovery Sources

```python
class DiscoverySource:
    """Base class for discovery sources."""
    
    @abstractmethod
    async def scan(self) -> List[DiscoveredProvider]:
        """Scan source for new providers."""
        pass

class GitHubScanner(DiscoverySource):
    """Scan GitHub for new AI projects."""
    
    async def scan(self) -> List[DiscoveredProvider]:
        """Scan GitHub trending repositories."""
        
        discoveries = []
        
        # Search for AI-related repositories
        search_queries = [
            "llm api",
            "ai inference",
            "language model",
            "chatbot api",
            "text generation"
        ]
        
        for query in search_queries:
            try:
                repos = await self.github.search_repos(
                    query=query,
                    sort="stars",
                    order="desc",
                    per_page=100
                )
                
                for repo in repos:
                    if self._is_ai_provider(repo):
                        discovery = self._extract_provider_info(repo)
                        discoveries.append(discovery)
            except Exception as e:
                logger.error(f"Error scanning GitHub: {e}")
                continue
        
        return discoveries
    
    def _is_ai_provider(self, repo) -> bool:
        """Check if repository is an AI provider."""
        
        # Check for API-related keywords
        api_keywords = ["api", "server", "inference", "endpoint", "rest"]
        
        if not any(keyword in repo.description.lower() for keyword in api_keywords):
            return False
        
        # Check for AI-related keywords
        ai_keywords = ["llm", "gpt", "transformer", "language model", "chat"]
        
        if not any(keyword in repo.description.lower() for keyword in ai_keywords):
            return False
        
        # Check for deployment readiness
        if repo.stars < 100:
            return False
        
        return True

class HuggingFaceScanner(DiscoverySource):
    """Scan Hugging Face for new models."""
    
    async def scan(self) -> List[DiscoveredProvider]:
        """Scan Hugging Face for new models."""
        
        discoveries = []
        
        # Get trending models
        try:
            models = await self.huggingface.get_trending_models(
                sort="likes",
                direction=-1,
                limit=100
            )
            
            for model in models:
                if self._is_deployable(model):
                    discovery = self._extract_model_info(model)
                    discoveries.append(discovery)
        except Exception as e:
            logger.error(f"Error scanning Hugging Face: {e}")
        
        return discoveries

class ProductHuntScanner(DiscoverySource):
    """Scan Product Hunt for new AI products."""
    
    async def scan(self) -> List[DiscoveredProvider]:
        """Scan Product Hunt for new AI products."""
        
        discoveries = []
        
        # Get recent AI products
        try:
            products = await self.producthunt.get_posts(
                topic="artificial-intelligence",
                sort="votes",
                order="desc",
                per_page=50
            )
            
            for product in products:
                if self._is_ai_api(product):
                    discovery = self._extract_product_info(product)
                    discoveries.append(discovery)
        except Exception as e:
            logger.error(f"Error scanning Product Hunt: {e}")
        
        return discoveries
```

### 2.3 Provider Evaluator

```python
class ProviderEvaluator:
    """Evaluate discovered providers."""
    
    async def evaluate(self, provider: DiscoveredProvider) -> EvaluationResult:
        """Evaluate a discovered provider."""
        
        scores = {}
        
        # Test API availability
        scores["availability"] = await self._test_availability(provider)
        
        # Test latency
        scores["latency"] = await self._test_latency(provider)
        
        # Test accuracy
        scores["accuracy"] = await self._test_accuracy(provider)
        
        # Test pricing
        scores["pricing"] = await self._evaluate_pricing(provider)
        
        # Test documentation
        scores["documentation"] = await self._evaluate_documentation(provider)
        
        # Calculate overall score
        overall_score = self._calculate_overall_score(scores)
        
        return EvaluationResult(
            provider=provider,
            scores=scores,
            overall_score=overall_score,
            recommended=overall_score >= 0.7
        )
    
    async def _test_availability(self, provider: DiscoveredProvider) -> float:
        """Test API availability."""
        
        try:
            # Make test request
            response = await self._make_test_request(provider)
            
            if response.status_code == 200:
                return 1.0
            elif response.status_code == 429:
                return 0.5  # Rate limited but exists
            else:
                return 0.0
        except Exception:
            return 0.0
    
    async def _test_latency(self, provider: DiscoveredProvider) -> float:
        """Test API latency."""
        
        latencies = []
        
        for _ in range(5):
            start_time = time.time()
            await self._make_test_request(provider)
            latency = time.time() - start_time
            latencies.append(latency)
        
        avg_latency = sum(latencies) / len(latencies)
        
        # Score: <1s = 1.0, >5s = 0.0
        if avg_latency < 1.0:
            return 1.0
        elif avg_latency > 5.0:
            return 0.0
        else:
            return 1.0 - (avg_latency - 1.0) / 4.0
    
    async def _test_accuracy(self, provider: DiscoveredProvider) -> float:
        """Test accuracy with test cases."""
        
        test_cases = [
            {"input": "What is 2+2?", "expected": "4"},
            {"input": "Write a Python function to add two numbers", "expected": "def add(a, b): return a + b"},
            {"input": "Explain what AI is", "expected": "Artificial intelligence"}
        ]
        
        correct = 0
        
        for test_case in test_cases:
            try:
                response = await self._make_test_request(
                    provider,
                    test_case["input"]
                )
                
                if self._evaluate_response(response, test_case["expected"]):
                    correct += 1
            except Exception:
                continue
        
        return correct / len(test_cases)
```

---

## 3. Continuous Monitoring

### 3.1 Provider Health Monitor

```python
class ProviderHealthMonitor:
    """Monitor provider health and performance."""
    
    async def monitor_all(self):
        """Monitor all providers continuously."""
        
        providers = await self.db.providers.find(status="active")
        
        for provider in providers:
            try:
                health = await self._check_provider_health(provider)
                await self._update_provider_health(provider.id, health)
                
                if health.status == HealthStatus.UNHEALTHY:
                    await self._handle_unhealthy_provider(provider)
            except Exception as e:
                logger.error(f"Error monitoring provider {provider.name}: {e}")
    
    async def _check_provider_health(self, provider: Provider) -> ProviderHealth:
        """Check provider health."""
        
        # Test API connectivity
        connectivity = await self._test_connectivity(provider)
        
        # Test response quality
        quality = await self._test_response_quality(provider)
        
        # Test latency
        latency = await self._test_latency(provider)
        
        # Test error rate
        error_rate = await self._get_error_rate(provider)
        
        # Determine overall health
        if connectivity and quality > 0.8 and latency < 5.0 and error_rate < 0.1:
            status = HealthStatus.HEALTHY
        elif connectivity and quality > 0.5:
            status = HealthStatus.DEGRADED
        else:
            status = HealthStatus.UNHEALTHY
        
        return ProviderHealth(
            provider_id=provider.id,
            status=status,
            connectivity=connectivity,
            quality_score=quality,
            avg_latency=latency,
            error_rate=error_rate,
            checked_at=datetime.utcnow()
        )
    
    async def _handle_unhealthy_provider(self, provider: Provider):
        """Handle unhealthy provider."""
        
        # Log incident
        incident = ProviderIncident(
            provider_id=provider.id,
            type=IncidentType.UNHEALTHY,
            started_at=datetime.utcnow(),
            status=IncidentStatus.OPEN
        )
        
        await self.db.incidents.insert(incident)
        
        # Notify admin
        await self._notify_admin(provider, incident)
        
        # Temporarily disable provider if critical
        if await self._is_critical_incident(incident):
            await self._disable_provider(provider.id)
```

### 3.2 Performance Benchmarking

```python
class PerformanceBenchmarker:
    """Benchmark provider performance."""
    
    async def run_benchmark(self, provider: Provider) -> BenchmarkResult:
        """Run performance benchmark."""
        
        test_queries = self._get_test_queries()
        
        results = []
        
        for query in test_queries:
            start_time = time.time()
            
            try:
                response = await provider.execute(query)
                latency = time.time() - start_time
                
                results.append(BenchmarkQueryResult(
                    query=query,
                    latency=latency,
                    tokens_used=response.tokens_used,
                    cost=response.cost,
                    success=True
                ))
            except Exception as e:
                latency = time.time() - start_time
                
                results.append(BenchmarkQueryResult(
                    query=query,
                    latency=latency,
                    tokens_used=0,
                    cost=0,
                    success=False,
                    error=str(e)
                ))
        
        # Calculate aggregate metrics
        successful = [r for r in results if r.success]
        
        return BenchmarkResult(
            provider_id=provider.id,
            total_queries=len(results),
            successful_queries=len(successful),
            success_rate=len(successful) / len(results),
            avg_latency=sum(r.latency for r in successful) / len(successful) if successful else 0,
            avg_tokens=sum(r.tokens_used for r in successful) / len(successful) if successful else 0,
            total_cost=sum(r.cost for r in successful),
            timestamp=datetime.utcnow()
        )
```

---

## 4. Automated Improvements

### 4.1 Routing Weight Optimizer

```python
class RoutingWeightOptimizer:
    """Automatically optimize routing weights based on performance."""
    
    async def optimize(self):
        """Optimize routing weights."""
        
        # Get recent performance data
        performance_data = await self._get_recent_performance()
        
        # Calculate optimal weights
        optimal_weights = self._calculate_optimal_weights(performance_data)
        
        # Update routing weights
        await self._update_routing_weights(optimal_weights)
        
        # Log optimization
        await self._log_optimization(performance_data, optimal_weights)
    
    def _calculate_optimal_weights(
        self,
        performance_data: Dict[str, ProviderPerformance]
    ) -> Dict[str, float]:
        """Calculate optimal routing weights."""
        
        weights = {}
        
        for provider, perf in performance_data.items():
            # Calculate score based on multiple factors
            score = 0.0
            
            # Quality factor (40%)
            score += perf.avg_quality * 0.4
            
            # Latency factor (30%)
            latency_score = max(0, 1.0 - perf.avg_latency / 10.0)
            score += latency_score * 0.3
            
            # Cost factor (20%)
            cost_score = max(0, 1.0 - perf.avg_cost / 0.1)
            score += cost_score * 0.2
            
            # Reliability factor (10%)
            score += perf.success_rate * 0.1
            
            weights[provider] = score
        
        # Normalize weights to sum to 1
        total = sum(weights.values())
        if total > 0:
            weights = {k: v / total for k, v in weights.items()}
        
        return weights
```

### 4.2 Provider Recommendation Engine

```python
class ProviderRecommendationEngine:
    """Recommend provider additions/removals."""
    
    async def analyze_and_recommend(self) -> List[Recommendation]:
        """Analyze performance and generate recommendations."""
        
        recommendations = []
        
        # Check for underperforming providers
        underperforming = await self._find_underperforming_providers()
        for provider in underperforming:
            recommendations.append(Recommendation(
                type=RecommendationType.REMOVE_PROVIDER,
                provider=provider.name,
                reason=f"Performance below threshold: {provider.quality_score:.2f}",
                priority=Priority.HIGH
            ))
        
        # Check for gaps in capabilities
        gaps = await self._find_capability_gaps()
        for gap in gaps:
            recommendations.append(Recommendation(
                type=RecommendationType.ADD_PROVIDER,
                provider=None,
                reason=f"Missing capability: {gap.description}",
                priority=Priority.MEDIUM
            ))
        
        # Check for pricing opportunities
        pricing_opps = await self._find_pricing_opportunities()
        for opp in pricing_opps:
            recommendations.append(Recommendation(
                type=RecommendationType.UPDATE_PRICING,
                provider=opp.provider,
                reason=f"Potential savings: ${opp.savings:.2f}/month",
                priority=Priority.LOW
            ))
        
        return recommendations
```

---

*Document version 1.0 — July 2026*
