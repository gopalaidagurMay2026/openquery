import pytest
from app.services.provider_selector import ProviderSelector
from app.services.query_classifier import QueryClassifier, QueryClassification, Intent, Complexity, Domain


@pytest.fixture
def selector():
    return ProviderSelector()


@pytest.fixture
def classifier():
    return QueryClassifier()


def test_select_provider_returns_string(selector, classifier):
    query = "Write a Python function"
    classification = classifier.classify(query)
    provider = selector.select_provider(classification)
    assert isinstance(provider, str)
    assert provider in selector.PROVIDERS


def test_select_providers_returns_list(selector, classifier):
    query = "Write a Python function"
    classification = classifier.classify(query)
    providers = selector.select_providers(classification, max_providers=3)
    assert isinstance(providers, list)
    assert len(providers) <= 3
    for p in providers:
        assert p in selector.PROVIDERS


def test_select_provider_coding_query(selector, classifier):
    query = "Implement a sorting algorithm in Python"
    classification = classifier.classify(query)
    provider = selector.select_provider(classification)
    assert provider in ["nvidia_nim", "groq", "cerebras", "mistral"]


def test_select_provider_fast_query(selector, classifier):
    query = "Hello"
    classification = classifier.classify(query)
    provider = selector.select_provider(classification)
    assert provider in ["groq", "cerebras", "cloudflare_workers_ai"]


def test_score_provider(selector, classifier):
    query = "Write a Python function"
    classification = classifier.classify(query)
    provider = selector.PROVIDERS["groq"]
    score = selector._score_provider(provider, classification)
    assert isinstance(score, float)
    assert 0 <= score <= 1


def test_get_provider_info(selector):
    info = selector.get_provider_info("groq")
    assert info is not None
    assert info.name == "groq"
    assert info.cost_per_1k_tokens == 0.0
    assert info.quality_score == 0.88


def test_get_provider_info_not_found(selector):
    info = selector.get_provider_info("nonexistent")
    assert info is None


def test_select_providers_respects_max(selector, classifier):
    query = "Analyze this data"
    classification = classifier.classify(query)
    providers = selector.select_providers(classification, max_providers=1)
    assert len(providers) == 1
