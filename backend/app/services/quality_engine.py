from dataclasses import dataclass, field
from typing import Dict, List, Optional
from enum import Enum
import time


class QualityMetric(Enum):
    HALLUCINATION = "hallucination"
    FAITHFULNESS = "faithfulness"
    RELEVANCE = "relevance"
    COHERENCE = "coherence"
    CONCISENESS = "conciseness"


@dataclass
class QualityScore:
    """Quality score for a single metric."""
    metric: QualityMetric
    score: float  # 0.0 to 1.0
    explanation: str
    confidence: float


@dataclass
class QualityReport:
    """Complete quality report for a response."""
    response: str
    query: str
    provider: str
    scores: List[QualityScore]
    overall_score: float
    grade: str  # A, B, C, D, F
    recommendations: List[str]
    evaluation_time_ms: float


class QualityEngine:
    """Evaluate response quality using hybrid approach (rule-based + LLM)."""

    GRADE_THRESHOLDS = {
        "A": 0.9,
        "B": 0.8,
        "C": 0.7,
        "D": 0.6,
        "F": 0.0
    }

    def __init__(self):
        self.metrics = [
            QualityMetric.HALLUCINATION,
            QualityMetric.FAITHFULNESS,
            QualityMetric.RELEVANCE,
            QualityMetric.COHERENCE,
            QualityMetric.CONCISENESS
        ]

    async def evaluate(
        self,
        response: str,
        query: str,
        provider: str,
        context: Optional[str] = None
    ) -> QualityReport:
        """Evaluate response quality across all metrics."""
        
        start_time = time.time()
        
        scores = []
        
        # 1. Check for hallucinations
        hallucination_score = await self._check_hallucination(
            response, query, context
        )
        scores.append(hallucination_score)
        
        # 2. Check faithfulness to query
        faithfulness_score = await self._check_faithfulness(
            response, query
        )
        scores.append(faithfulness_score)
        
        # 3. Check relevance
        relevance_score = await self._check_relevance(
            response, query
        )
        scores.append(relevance_score)
        
        # 4. Check coherence
        coherence_score = await self._check_coherence(response)
        scores.append(coherence_score)
        
        # 5. Check conciseness
        conciseness_score = await self._check_conciseness(
            response, query
        )
        scores.append(conciseness_score)
        
        # Calculate overall score
        overall_score = self._calculate_overall_score(scores)
        
        # Determine grade
        grade = self._determine_grade(overall_score)
        
        # Generate recommendations
        recommendations = self._generate_recommendations(scores)
        
        evaluation_time = (time.time() - start_time) * 1000
        
        return QualityReport(
            response=response,
            query=query,
            provider=provider,
            scores=scores,
            overall_score=overall_score,
            grade=grade,
            recommendations=recommendations,
            evaluation_time_ms=evaluation_time
        )

    async def _check_hallucination(
        self,
        response: str,
        query: str,
        context: Optional[str]
    ) -> QualityScore:
        """Check for hallucinated content."""
        
        # Rule-based checks
        issues = []
        
        # Check for specific claims without evidence
        claim_indicators = [
            "studies show", "research indicates", "experts say",
            "statistics show", "data shows", "according to"
        ]
        
        response_lower = response.lower()
        for indicator in claim_indicators:
            if indicator in response_lower:
                # Check if context supports the claim
                if context and indicator in context.lower():
                    continue
                issues.append(f"Unverified claim: '{indicator}'")
        
        # Check for overly specific numbers without sources
        import re
        numbers = re.findall(r'\d+\.?\d*%', response)
        if len(numbers) > 3:
            issues.append("Multiple specific statistics without citations")
        
        # Calculate score (1.0 = no hallucinations, 0.0 = many hallucinations)
        score = max(0.0, 1.0 - (len(issues) * 0.2))
        
        explanation = "No hallucinations detected" if not issues else \
            f"Potential issues: {'; '.join(issues[:3])}"
        
        return QualityScore(
            metric=QualityMetric.HALLUCINATION,
            score=score,
            explanation=explanation,
            confidence=0.8
        )

    async def _check_faithfulness(
        self,
        response: str,
        query: str
    ) -> QualityScore:
        """Check if response is faithful to the query."""
        
        # Simple keyword overlap check
        query_words = set(query.lower().split())
        response_words = set(response.lower().split())
        
        # Remove common stop words
        stop_words = {
            "the", "a", "an", "is", "are", "was", "were", "be",
            "been", "being", "have", "has", "had", "do", "does",
            "did", "will", "would", "could", "should", "may",
            "might", "can", "shall", "to", "of", "in", "for",
            "on", "with", "at", "by", "from", "as", "into"
        }
        
        query_words -= stop_words
        response_words -= stop_words
        
        if not query_words:
            return QualityScore(
                metric=QualityMetric.FAITHFULNESS,
                score=0.8,
                explanation="Query too short for meaningful faithfulness check",
                confidence=0.5
            )
        
        # Calculate overlap
        overlap = query_words.intersection(response_words)
        faithfulness = len(overlap) / len(query_words)
        
        # Bonus for addressing the query intent
        intent_bonus = 0.0
        query_lower = query.lower()
        response_lower = response.lower()
        
        if any(word in response_lower for word in ["yes", "no", "correct", "incorrect"]):
            if any(word in query_lower for word in ["is", "are", "do", "does", "can"]):
                intent_bonus = 0.1
        
        final_score = min(faithfulness + intent_bonus, 1.0)
        
        explanation = f"Query word coverage: {faithfulness:.0%}"
        
        return QualityScore(
            metric=QualityMetric.FAITHFULNESS,
            score=final_score,
            explanation=explanation,
            confidence=0.7
        )

    async def _check_relevance(
        self,
        response: str,
        query: str
    ) -> QualityScore:
        """Check response relevance to query."""
        
        # Check if response addresses the query topic
        query_lower = query.lower()
        response_lower = response.lower()
        
        # Simple topic matching
        relevance_score = 0.5  # Base score
        
        # Check for direct answers
        direct_answer_indicators = [
            "yes", "no", "here", "this", "that",
            "first", "second", "third", "finally"
        ]
        
        if any(ind in response_lower for ind in direct_answer_indicators):
            relevance_score += 0.2
        
        # Check for structure
        if any(marker in response for marker in ["1.", "2.", "3.", "-", "*"]):
            relevance_score += 0.1
        
        # Check for examples
        if any(word in response_lower for word in ["example", "for instance", "such as"]):
            relevance_score += 0.1
        
        # Check length appropriateness
        response_words = len(response.split())
        query_words = len(query.split())
        
        if response_words > query_words * 2:
            relevance_score += 0.1  # Detailed response
        
        final_score = min(relevance_score, 1.0)
        
        return QualityScore(
            metric=QualityMetric.RELEVANCE,
            score=final_score,
            explanation=f"Response addresses query with {final_score:.0%} relevance",
            confidence=0.7
        )

    async def _check_coherence(self, response: str) -> QualityScore:
        """Check response coherence and structure."""
        
        coherence_score = 0.5  # Base score
        
        # Check for paragraphs
        paragraphs = response.split('\n\n')
        if len(paragraphs) > 1:
            coherence_score += 0.1
        
        # Check for logical flow
        sentences = response.split('.')
        if len(sentences) > 1:
            coherence_score += 0.1
        
        # Check for transitions
        transitions = [
            "however", "therefore", "moreover", "furthermore",
            "in addition", "consequently", "as a result"
        ]
        
        response_lower = response.lower()
        if any(trans in response_lower for trans in transitions):
            coherence_score += 0.1
        
        # Check for conclusion
        conclusion_indicators = [
            "in conclusion", "to summarize", "overall",
            "in summary", "finally", "ultimately"
        ]
        
        if any(ind in response_lower for ind in conclusion_indicators):
            coherence_score += 0.1
        
        # Check for proper sentences
        if response.rstrip().endswith('.'):
            coherence_score += 0.1
        
        final_score = min(coherence_score, 1.0)
        
        return QualityScore(
            metric=QualityMetric.COHERENCE,
            score=final_score,
            explanation=f"Response structure: {final_score:.0%} coherent",
            confidence=0.6
        )

    async def _check_conciseness(
        self,
        response: str,
        query: str
    ) -> QualityScore:
        """Check response conciseness."""
        
        response_words = len(response.split())
        query_words = len(query.split())
        
        # Ideal ratio depends on query complexity
        if query_words < 10:
            ideal_ratio = 3  # Simple queries need brief answers
        elif query_words < 30:
            ideal_ratio = 5  # Medium queries need more detail
        else:
            ideal_ratio = 8  # Complex queries need thorough answers
        
        actual_ratio = response_words / max(query_words, 1)
        
        # Calculate score based on how close to ideal
        if actual_ratio <= ideal_ratio:
            score = 1.0 - (ideal_ratio - actual_ratio) / ideal_ratio * 0.3
        else:
            score = 1.0 - (actual_ratio - ideal_ratio) / ideal_ratio * 0.5
        
        score = max(0.3, min(score, 1.0))
        
        return QualityScore(
            metric=QualityMetric.CONCISENESS,
            score=score,
            explanation=f"Response length: {response_words} words (ideal: {int(query_words * ideal_ratio)})",
            confidence=0.6
        )

    def _calculate_overall_score(self, scores: List[QualityScore]) -> float:
        """Calculate weighted overall score."""
        
        weights = {
            QualityMetric.HALLUCINATION: 0.25,
            QualityMetric.FAITHFULNESS: 0.25,
            QualityMetric.RELEVANCE: 0.20,
            QualityMetric.COHERENCE: 0.15,
            QualityMetric.CONCISENESS: 0.15
        }
        
        weighted_sum = sum(
            score.score * weights.get(score.metric, 0.2)
            for score in scores
        )
        
        return weighted_sum

    def _determine_grade(self, score: float) -> str:
        """Determine letter grade from score."""
        
        for grade, threshold in self.GRADE_THRESHOLDS.items():
            if score >= threshold:
                return grade
        
        return "F"

    def _generate_recommendations(
        self,
        scores: List[QualityScore]
    ) -> List[str]:
        """Generate improvement recommendations."""
        
        recommendations = []
        
        for score in scores:
            if score.score < 0.7:
                if score.metric == QualityMetric.HALLUCINATION:
                    recommendations.append(
                        "Add citations or remove unverified claims"
                    )
                elif score.metric == QualityMetric.FAITHFULNESS:
                    recommendations.append(
                        "Ensure response directly addresses the query"
                    )
                elif score.metric == QualityMetric.RELEVANCE:
                    recommendations.append(
                        "Focus on the main topic of the query"
                    )
                elif score.metric == QualityMetric.COHERENCE:
                    recommendations.append(
                        "Add transitions and improve structure"
                    )
                elif score.metric == QualityMetric.CONCISENESS:
                    recommendations.append(
                        "Adjust response length to match query complexity"
                    )
        
        return recommendations


class TestCaseDatabase:
    """Database of test cases for quality evaluation."""

    def __init__(self):
        self.test_cases: Dict[str, List[dict]] = {}
        self._initialize_default_cases()

    def _initialize_default_cases(self):
        """Initialize with default test cases."""
        
        self.test_cases = {
            "coding": [
                {
                    "query": "Write a Python function to calculate factorial",
                    "expected_patterns": ["def ", "factorial", "return"],
                    "quality_threshold": 0.8
                },
                {
                    "query": "Debug this code: def add(a, b): return a - b",
                    "expected_patterns": ["add", "+", "correct"],
                    "quality_threshold": 0.7
                }
            ],
            "writing": [
                {
                    "query": "Write a professional email to request a meeting",
                    "expected_patterns": ["Dear", "meeting", "regards"],
                    "quality_threshold": 0.8
                },
                {
                    "query": "Create a blog post about AI trends",
                    "expected_patterns": ["AI", "trends", "paragraph"],
                    "quality_threshold": 0.7
                }
            ],
            "analysis": [
                {
                    "query": "Compare Python and JavaScript for web development",
                    "expected_patterns": ["Python", "JavaScript", "compare"],
                    "quality_threshold": 0.8
                },
                {
                    "query": "Analyze the pros and cons of remote work",
                    "expected_patterns": ["pros", "cons", "remote"],
                    "quality_threshold": 0.7
                }
            ]
        }

    def get_test_cases(self, domain: str) -> List[dict]:
        """Get test cases for a domain."""
        return self.test_cases.get(domain, [])

    def add_test_case(self, domain: str, test_case: dict):
        """Add a new test case."""
        if domain not in self.test_cases:
            self.test_cases[domain] = []
        self.test_cases[domain].append(test_case)

    def get_random_test_case(self, domain: str) -> Optional[dict]:
        """Get a random test case for a domain."""
        import random
        cases = self.get_test_cases(domain)
        if cases:
            return random.choice(cases)
        return None
