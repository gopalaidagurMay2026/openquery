from dataclasses import dataclass
from enum import Enum
from typing import List
import re


class Intent(Enum):
    CODING = "coding"
    WRITING = "writing"
    ANALYSIS = "analysis"
    CREATIVE = "creative"
    CHAT = "chat"


class Complexity(Enum):
    SIMPLE = "simple"
    MEDIUM = "medium"
    COMPLEX = "complex"


class Domain(Enum):
    TECHNICAL = "technical"
    CREATIVE = "creative"
    BUSINESS = "business"
    PERSONAL = "personal"


@dataclass
class QueryClassification:
    intent: Intent
    complexity: Complexity
    domain: Domain
    token_count: int


class QueryClassifier:
    """Classify queries using rules-based approach."""
    
    INTENT_KEYWORDS = {
        Intent.CODING: [
            "code", "function", "class", "debug", "error",
            "implement", "algorithm", "syntax", "programming",
            "python", "javascript", "java", "sql", "html", "css"
        ],
        Intent.WRITING: [
            "write", "essay", "article", "blog", "content",
            "copy", "text", "paragraph", "story", "draft"
        ],
        Intent.ANALYSIS: [
            "analyze", "compare", "evaluate", "explain",
            "summarize", "review", "assess", "calculate"
        ],
        Intent.CREATIVE: [
            "create", "design", "brainstorm", "imagine",
            "generate", "invent", "compose", "draw"
        ],
        Intent.CHAT: [
            "hello", "hi", "hey", "how are you",
            "what's up", "tell me", "what is"
        ]
    }
    
    DOMAIN_KEYWORDS = {
        Domain.TECHNICAL: ["code", "programming", "algorithm", "api", "database", "server"],
        Domain.BUSINESS: ["business", "marketing", "sales", "strategy", "revenue", "customer"],
        Domain.CREATIVE: ["creative", "design", "write", "story", "imagine", "brainstorm"],
        Domain.PERSONAL: ["personal", "help", "advice", "recommend", "suggest", "opinion"]
    }
    
    def classify(self, query: str) -> QueryClassification:
        """Classify a query."""
        
        # Preprocess
        processed = query.lower().strip()
        
        # Classify intent
        intent = self._classify_intent(processed)
        
        # Score complexity
        complexity = self._score_complexity(processed, intent)
        
        # Classify domain
        domain = self._classify_domain(processed, intent)
        
        # Estimate token count
        token_count = len(processed.split())
        
        return QueryClassification(
            intent=intent,
            complexity=complexity,
            domain=domain,
            token_count=token_count
        )
    
    def _classify_intent(self, text: str) -> Intent:
        """Classify query intent."""
        
        intent_scores = {}
        
        for intent, keywords in self.INTENT_KEYWORDS.items():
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
        complexity_indicators = [
            "step by step", "in detail", "comprehensive",
            "multiple parts", "first...then...finally",
            "compare and contrast", "pros and cons"
        ]
        
        for indicator in complexity_indicators:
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
        
        # Score each domain
        domain_scores = {}
        for domain, keywords in self.DOMAIN_KEYWORDS.items():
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
