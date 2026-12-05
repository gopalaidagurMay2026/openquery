#!/usr/bin/env python3
"""
Provider API Test Script
Tests each provider's API implementation to catch format issues.

Usage:
    python3 test_providers.py                    # Test all configured providers
    python3 test_providers.py groq google_ai     # Test specific providers
"""

import asyncio
import os
import sys
import time
from pathlib import Path

# Load .env
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / "backend" / ".env")

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from app.services.providers import (
    get_provider, get_all_free_providers, get_tier1_free_providers,
    GoogleAIProvider, GroqProvider, OpenRouterFreeProvider, MistralProvider,
    CerebrasProvider, CloudflareWorkersAIProvider, HuggingFaceProvider,
    NVIDIANIMProvider, SambaNovaProvider, FireworksAIProvider,
    XAIProvider, DeepSeekProvider, OpenAIProvider, AnthropicProvider,
    TogetherAIProvider, AI21LabsProvider, FreeTheAiProvider,
    ZeroLimitAIProvider, OllamaProvider
)

# All providers with their env var names
PROVIDERS = {
    "google_ai": (GoogleAIProvider, "GOOGLE_AI_API_KEY"),
    "groq": (GroqProvider, "GROQ_API_KEY"),
    "openrouter_free": (OpenRouterFreeProvider, "OPENROUTER_API_KEY"),
    "mistral": (MistralProvider, "MISTRAL_API_KEY"),
    "cerebras": (CerebrasProvider, "CEREBRAS_API_KEY"),
    "cloudflare": (CloudflareWorkersAIProvider, "CLOUDFLARE_API_KEY"),
    "huggingface": (HuggingFaceProvider, "HUGGINGFACE_API_KEY"),
    "nvidia_nim": (NVIDIANIMProvider, "NVIDIA_API_KEY"),
    "sambanova": (SambaNovaProvider, "SAMBANOVA_API_KEY"),
    "fireworks": (FireworksAIProvider, "FIREWORKS_API_KEY"),
    "xai": (XAIProvider, "XAI_API_KEY"),
    "deepseek": (DeepSeekProvider, "DEEPSEEK_API_KEY"),
    "openai": (OpenAIProvider, "OPENAI_API_KEY"),
    "anthropic": (AnthropicProvider, "ANTHROPIC_API_KEY"),
    "together": (TogetherAIProvider, "TOGETHER_API_KEY"),
    "ai21": (AI21LabsProvider, "AI21_API_KEY"),
    "freetheai": (FreeTheAiProvider, "FREETHEAI_API_KEY"),
    "zerolimitai": (ZeroLimitAIProvider, "ZEROLIMITAI_API_KEY"),
}

TEST_QUERY = "Say hello in one sentence."


async def test_provider(name: str, provider_class, env_var: str):
    """Test a single provider."""
    api_key = os.getenv(env_var, "")
    
    if not api_key:
        return {
            "name": name,
            "status": "⏭️  SKIP",
            "reason": f"No {env_var} set",
            "latency": None,
            "response_preview": None
        }
    
    provider = provider_class(api_key=api_key)
    
    try:
        start = time.time()
        response = await provider.execute(TEST_QUERY)
        latency = time.time() - start
        
        # Check if we got a real response (not mock)
        is_mock = "Demo Mode" in response.content or "No API Key" in response.content
        
        if is_mock:
            return {
                "name": name,
                "status": "❌ FAIL",
                "reason": "Got mock response despite having API key",
                "latency": latency,
                "response_preview": response.content[:100]
            }
        
        return {
            "name": name,
            "status": "✅ PASS",
            "reason": None,
            "latency": latency,
            "response_preview": response.content[:100],
            "model": response.model,
            "tokens": response.tokens_used,
            "cost": response.cost
        }
    except Exception as e:
        return {
            "name": name,
            "status": "❌ FAIL",
            "reason": str(e)[:200],
            "latency": None,
            "response_preview": None
        }


async def main():
    # Determine which providers to test
    if len(sys.argv) > 1:
        test_names = sys.argv[1:]
    else:
        test_names = list(PROVIDERS.keys())
    
    print(f"\n{'='*60}")
    print(f"  AI Query Router — Provider API Test")
    print(f"  Testing {len(test_names)} providers with query: \"{TEST_QUERY}\"")
    print(f"{'='*60}\n")
    
    results = []
    for name in test_names:
        if name not in PROVIDERS:
            print(f"  ⚠️  Unknown provider: {name}")
            continue
        
        provider_class, env_var = PROVIDERS[name]
        print(f"  Testing {name}...", end=" ", flush=True)
        result = await test_provider(name, provider_class, env_var)
        results.append(result)
        print(result["status"])
    
    # Print summary
    print(f"\n{'='*60}")
    print(f"  RESULTS")
    print(f"{'='*60}\n")
    
    passed = [r for r in results if "PASS" in r["status"]]
    failed = [r for r in results if "FAIL" in r["status"]]
    skipped = [r for r in results if "SKIP" in r["status"]]
    
    for r in passed:
        print(f"  {r['status']}  {r['name']}")
        if r.get("model"):
            print(f"         Model: {r['model']} | Tokens: {r['tokens']} | Cost: ${r['cost']:.6f} | Latency: {r['latency']:.2f}s")
        if r.get("response_preview"):
            print(f"         Response: {r['response_preview']}...")
        print()
    
    for r in failed:
        print(f"  {r['status']}  {r['name']}")
        print(f"         Error: {r['reason']}")
        print()
    
    for r in skipped:
        print(f"  {r['status']}  {r['name']} — {r['reason']}")
    
    print(f"\n{'='*60}")
    print(f"  Summary: {len(passed)} passed, {len(failed)} failed, {len(skipped)} skipped")
    print(f"{'='*60}\n")
    
    return 1 if failed else 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
