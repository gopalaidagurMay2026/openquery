from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
import json


class Domain(Enum):
    CODING = "coding"
    WRITING = "writing"
    ANALYSIS = "analysis"
    CREATIVE = "creative"
    MATH = "math"
    GENERAL = "general"


@dataclass
class OptimizedPrompt:
    """Optimized prompt with metadata."""
    original: str
    optimized: str
    domain: Domain
    improvements: List[str]
    expected_quality_gain: float
    provider_specific: Dict[str, str] = field(default_factory=dict)


class PromptOptimizer:
    """Auto-optimize user prompts using DSPy principles."""

    # Domain-specific optimization templates
    DOMAIN_TEMPLATES = {
        Domain.CODING: {
            "prefix": "You are an expert programmer. ",
            "instructions": [
                "Provide working code with proper error handling",
                "Include type hints where applicable",
                "Add concise comments for complex logic",
                "Consider edge cases and performance"
            ],
            "format": "code_block"
        },
        Domain.WRITING: {
            "prefix": "You are a professional writer. ",
            "instructions": [
                "Use clear, concise language",
                "Maintain consistent tone and style",
                "Structure with proper paragraphs",
                "Engage the reader with compelling content"
            ],
            "format": "structured"
        },
        Domain.ANALYSIS: {
            "prefix": "You are an analytical expert. ",
            "instructions": [
                "Break down the problem systematically",
                "Consider multiple perspectives",
                "Support claims with evidence",
                "Provide actionable insights"
            ],
            "format": "structured"
        },
        Domain.CREATIVE: {
            "prefix": "You are a creative genius. ",
            "instructions": [
                "Think outside the box",
                "Use vivid imagery and metaphors",
                "Create engaging narratives",
                "Balance creativity with clarity"
            ],
            "format": "narrative"
        },
        Domain.MATH: {
            "prefix": "You are a mathematics expert. ",
            "instructions": [
                "Show step-by-step reasoning",
                "Use proper mathematical notation",
                "Verify your calculations",
                "Explain concepts clearly"
            ],
            "format": "step_by_step"
        },
        Domain.GENERAL: {
            "prefix": "You are a helpful assistant. ",
            "instructions": [
                "Provide accurate information",
                "Be clear and concise",
                "Address the user's needs directly",
                "Offer additional context when helpful"
            ],
            "format": "natural"
        }
    }

    def __init__(self):
        self.optimization_cache: Dict[str, OptimizedPrompt] = {}
        self.domain_classifier = self._build_domain_classifier()

    def optimize(
        self,
        prompt: str,
        domain: Optional[Domain] = None,
        provider: Optional[str] = None
    ) -> OptimizedPrompt:
        """Optimize a user prompt for better results."""
        
        # Check cache
        cache_key = f"{prompt}:{domain}:{provider}"
        if cache_key in self.optimization_cache:
            return self.optimization_cache[cache_key]
        
        # Auto-detect domain if not provided
        if domain is None:
            domain = self._detect_domain(prompt)
        
        # Get domain template
        template = self.DOMAIN_TEMPLATES[domain]
        
        # Apply optimizations
        improvements = []
        optimized = prompt
        
        # 1. Add domain context
        if not self._has_domain_context(prompt, domain):
            optimized = template["prefix"] + optimized
            improvements.append("Added domain expertise context")
        
        # 2. Add formatting instructions
        if not self._has_formatting_instructions(prompt):
            format_instruction = self._get_format_instruction(template["format"])
            optimized = optimized + "\n\n" + format_instruction
            improvements.append("Added formatting instructions")
        
        # 3. Add quality constraints
        if not self._has_quality_constraints(prompt):
            quality_constraints = self._get_quality_constraints(domain)
            optimized = optimized + "\n\n" + quality_constraints
            improvements.append("Added quality constraints")
        
        # 4. Optimize for provider if specified
        provider_specific = {}
        if provider:
            provider_specific = self._optimize_for_provider(optimized, provider)
            if provider_specific:
                improvements.append(f"Optimized for {provider}")
        
        # Calculate expected quality gain
        expected_gain = self._estimate_quality_gain(
            prompt, optimized, domain, improvements
        )
        
        result = OptimizedPrompt(
            original=prompt,
            optimized=optimized,
            domain=domain,
            improvements=improvements,
            expected_quality_gain=expected_gain,
            provider_specific=provider_specific
        )
        
        # Cache result
        self.optimization_cache[cache_key] = result
        
        return result

    def _detect_domain(self, prompt: str) -> Domain:
        """Auto-detect domain from prompt content."""
        
        prompt_lower = prompt.lower()
        
        # Domain detection keywords
        domain_keywords = {
            Domain.CODING: [
                "code", "function", "class", "debug", "error",
                "implement", "algorithm", "api", "database",
                "python", "javascript", "java", "sql", "html", "css"
            ],
            Domain.WRITING: [
                "write", "essay", "article", "blog", "content",
                "copy", "text", "paragraph", "story", "draft",
                "blog post", "email", "letter"
            ],
            Domain.ANALYSIS: [
                "analyze", "compare", "evaluate", "explain",
                "summarize", "review", "assess", "calculate",
                "pros and cons", "research", "data"
            ],
            Domain.CREATIVE: [
                "create", "design", "brainstorm", "imagine",
                "generate", "invent", "compose", "draw",
                "story", "poem", "creative"
            ],
            Domain.MATH: [
                "calculate", "solve", "equation", "formula",
                "proof", "theorem", "math", "statistics",
                "probability", "algebra", "calculus"
            ]
        }
        
        # Score each domain
        scores = {}
        for domain, keywords in domain_keywords.items():
            score = sum(1 for kw in keywords if kw in prompt_lower)
            scores[domain] = score
        
        # Return highest scoring domain
        if scores:
            best_domain = max(scores, key=scores.get)
            if scores[best_domain] > 0:
                return best_domain
        
        return Domain.GENERAL

    def _has_domain_context(self, prompt: str, domain: Domain) -> bool:
        """Check if prompt already has domain context."""
        
        template = self.DOMAIN_TEMPLATES[domain]
        prefix_keywords = template["prefix"].lower().split()
        
        prompt_lower = prompt.lower()
        return any(kw in prompt_lower for kw in prefix_keywords)

    def _has_formatting_instructions(self, prompt: str) -> bool:
        """Check if prompt has formatting instructions."""
        
        format_indicators = [
            "format", "structure", "organize",
            "bullet points", "numbered list", "markdown",
            "code block", "json", "table"
        ]
        
        prompt_lower = prompt.lower()
        return any(ind in prompt_lower for ind in format_indicators)

    def _has_quality_constraints(self, prompt: str) -> bool:
        """Check if prompt has quality constraints."""
        
        quality_indicators = [
            "ensure", "must", "should", "important",
            "critical", "essential", "quality", "accurate"
        ]
        
        prompt_lower = prompt.lower()
        return any(ind in prompt_lower for ind in quality_indicators)

    def _get_format_instruction(self, format_type: str) -> str:
        """Get format-specific instruction."""
        
        formats = {
            "code_block": "Format your response with proper code blocks using markdown syntax.",
            "structured": "Structure your response with clear headings and paragraphs.",
            "narrative": "Write in an engaging narrative style with smooth transitions.",
            "step_by_step": "Present your solution in clear, numbered steps.",
            "natural": "Provide your response in a clear, natural format."
        }
        
        return formats.get(format_type, "")

    def _get_quality_constraints(self, domain: Domain) -> str:
        """Get domain-specific quality constraints."""
        
        constraints = {
            Domain.CODING: "Ensure your code is production-ready, handles edge cases, and follows best practices.",
            Domain.WRITING: "Ensure your writing is error-free, well-structured, and engaging.",
            Domain.ANALYSIS: "Ensure your analysis is thorough, evidence-based, and actionable.",
            Domain.CREATIVE: "Ensure your creative work is original, engaging, and well-crafted.",
            Domain.MATH: "Ensure your mathematical solution is accurate and well-explained.",
            Domain.GENERAL: "Ensure your response is accurate, helpful, and well-organized."
        }
        
        return constraints.get(domain, "")

    def _optimize_for_provider(self, prompt: str, provider: str) -> Dict[str, str]:
        """Optimize prompt for specific provider."""
        
        provider_optimizations = {
            "nvidia_nim": {
                "suffix": "\n\nProvide a detailed, comprehensive response.",
                "max_tokens": 4096
            },
            "groq": {
                "suffix": "\n\nProvide a concise, direct response.",
                "max_tokens": 2048
            },
            "together": {
                "suffix": "\n\nProvide a balanced, thorough response.",
                "max_tokens": 4096
            },
            "huggingface": {
                "suffix": "\n\nProvide a clear, informative response.",
                "max_tokens": 2048
            },
            "openai": {
                "suffix": "",
                "max_tokens": 4096
            },
            "google": {
                "suffix": "\n\nProvide a comprehensive response with examples.",
                "max_tokens": 8192
            }
        }
        
        return provider_optimizations.get(provider, {})

    def _estimate_quality_gain(
        self,
        original: str,
        optimized: str,
        domain: Domain,
        improvements: List[str]
    ) -> float:
        """Estimate expected quality improvement."""
        
        # Base gain from improvements
        base_gain = len(improvements) * 0.1
        
        # Domain-specific gains
        domain_gains = {
            Domain.CODING: 0.15,
            Domain.WRITING: 0.12,
            Domain.ANALYSIS: 0.10,
            Domain.CREATIVE: 0.08,
            Domain.MATH: 0.18,
            Domain.GENERAL: 0.05
        }
        
        domain_gain = domain_gains.get(domain, 0.05)
        
        # Length factor (longer prompts often get better results)
        length_ratio = len(optimized) / max(len(original), 1)
        length_gain = min((length_ratio - 1) * 0.1, 0.1)
        
        total_gain = base_gain + domain_gain + length_gain
        
        return min(total_gain, 0.5)  # Cap at 50% improvement

    def _build_domain_classifier(self):
        """Build a simple domain classifier."""
        return self._detect_domain
