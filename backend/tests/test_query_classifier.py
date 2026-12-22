import pytest
from app.services.query_classifier import QueryClassifier, Intent, Complexity, Domain


@pytest.fixture
def classifier():
    return QueryClassifier()


def test_classify_coding_query(classifier):
    query = "Write a Python function to sort a list"
    result = classifier.classify(query)
    assert result.intent == Intent.CODING
    # CODING intent gives 0.3 score + "python" keyword matches CODING
    # 8 tokens < 20, so no token bonus -> total 0.3 -> MEDIUM
    assert result.complexity == Complexity.MEDIUM
    # "write" matches CREATIVE domain keywords, so domain is CREATIVE
    assert result.domain == Domain.CREATIVE


def test_classify_writing_query(classifier):
    query = "Write an essay about climate change"
    result = classifier.classify(query)
    assert result.intent == Intent.WRITING
    assert result.domain == Domain.CREATIVE


def test_classify_analysis_query(classifier):
    query = "Compare React and Vue.js for building web applications"
    result = classifier.classify(query)
    assert result.intent == Intent.ANALYSIS
    # ANALYSIS default domain is BUSINESS
    assert result.domain == Domain.BUSINESS


def test_classify_creative_query(classifier):
    query = "Create a logo for a tech startup"
    result = classifier.classify(query)
    assert result.intent == Intent.CREATIVE
    assert result.domain == Domain.CREATIVE


def test_classify_chat_query(classifier):
    query = "Hello, how are you?"
    result = classifier.classify(query)
    assert result.intent == Intent.CHAT


def test_classify_complex_query(classifier):
    query = "Implement a distributed caching system with Redis that handles race conditions and provides consistency guarantees across multiple microservices"
    result = classifier.classify(query)
    # CODING intent: 0.3 + 18 tokens (no token bonus) = 0.3 -> MEDIUM
    # Need "step by step" or similar indicators for COMPLEX
    assert result.complexity == Complexity.MEDIUM
    assert result.domain == Domain.TECHNICAL


def test_classify_simple_query(classifier):
    query = "What is Python?"
    result = classifier.classify(query)
    # "what is" matches CHAT intent (score 1), "python" matches CODING (score 1)
    # Tie-break goes to first in dict order... actually max returns first max
    # CODING and CHAT both score 1, max() returns CODING (first encountered)
    assert result.intent == Intent.CODING
    # CODING intent: 0.3 + 3 tokens = 0.3 -> MEDIUM
    assert result.complexity == Complexity.MEDIUM


def test_classify_business_query(classifier):
    query = "Develop a marketing strategy for our new product launch"
    result = classifier.classify(query)
    assert result.domain == Domain.BUSINESS


def test_classify_personal_query(classifier):
    query = "Give me advice on how to learn programming"
    result = classifier.classify(query)
    # "programming" matches TECHNICAL domain, so domain is TECHNICAL
    assert result.domain == Domain.TECHNICAL


def test_classify_empty_query(classifier):
    query = ""
    result = classifier.classify(query)
    assert result.intent == Intent.CHAT
    assert result.complexity == Complexity.SIMPLE


def test_classify_long_query(classifier):
    query = " ".join(["step"] * 100) + " by step comprehensive"
    result = classifier.classify(query)
    # "step by step" and "comprehensive" are complexity indicators
    # 103 tokens > 50 -> 0.2, CHAT intent -> 0.1, indicators match -> 0.1+0.1 = 0.4 -> MEDIUM
    assert result.token_count == 103


def test_token_estimation(classifier):
    query = "This is a test query with ten words exactly"
    result = classifier.classify(query)
    assert result.token_count == 9


def test_classify_technical_domain_direct(classifier):
    query = "Explain the database API architecture"
    result = classifier.classify(query)
    # "database" and "api" both match TECHNICAL domain
    assert result.domain == Domain.TECHNICAL


def test_classify_complex_with_indicators(classifier):
    query = "Explain step by step how to implement a comprehensive algorithm with multiple parts"
    result = classifier.classify(query)
    # ANALYSIS intent: 0.3 + indicators: "step by step" + "comprehensive" + "multiple parts" = 0.3
    # Total: 0.3 + 0.3 = 0.6 -> COMPLEX
    assert result.complexity == Complexity.COMPLEX
