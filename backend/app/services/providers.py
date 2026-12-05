from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, AsyncIterator, Set
import asyncio
import json
import re
import time
import httpx
import os


@dataclass
class ProviderResponse:
    """Response from a provider."""
    content: str
    model: str
    tokens_used: int
    cost: float
    latency_ms: float = 0.0
    provider: str = ""
    tool_calls: Optional[List[Dict[str, Any]]] = None
    finish_reason: str = 'stop'
    prompt_tokens: int = 0
    completion_tokens: int = 0
    is_demo: bool = False
    rate_limit_headers: Optional[Dict[str, str]] = None


def _capture_rate_limit_headers(headers: Any) -> Dict[str, str]:
    """Extract standard rate-limit headers from httpx.Headers cleanly."""
    if not headers:
        return {}
    captured: Dict[str, str] = {}
    for k, v in headers.items():
        lk = str(k).lower()
        if lk.startswith("x-ratelimit-") or lk in ("retry-after",):
            captured[lk] = str(v)
    return captured


def _record_provider_quota(provider_name: str, tokens_used: int, headers: Optional[Dict[str, str]] = None) -> None:
    """Persist tokens/requests + rate-limit headers to SQLite quota usage table safely."""
    try:
        from app.services.memory_store import get_memory_store
        get_memory_store().record_provider_usage(
            provider=provider_name,
            tokens_used=max(0, int(tokens_used or 0)),
            requests_delta=1,
            headers=headers or {},
        )
    except Exception:
        pass


def is_demo_response(resp_or_text) -> bool:
    """Check if response is empty or a demo/mock response."""
    if not resp_or_text:
        return True
    if getattr(resp_or_text, 'is_demo', False):
        return True
    text = getattr(resp_or_text, 'content', resp_or_text)
    if text is None:
        return getattr(resp_or_text, 'tool_calls', None) is None
    if not isinstance(text, str):
        text = str(text)
    return 'Demo Mode' in text or 'No API Key Configured' in text


def _extract_text_content(content: Any) -> str:
    """Normalize OpenAI content (str, list of parts, or None) to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            item.get("text", "") for item in content if isinstance(item, dict) and item.get("text")
        )
    if content is None:
        return ""
    return str(content)


def _flatten_messages_to_text(messages: List[Dict[str, Any]]) -> str:
    """Flatten structured OpenAI chat messages into a single prompt string."""
    parts = []
    for msg in messages:
        role = msg.get("role", "user").upper()
        text = _extract_text_content(msg.get("content"))
        if msg.get("tool_calls"):
            text = f"{text}\nTool calls: {json.dumps(msg['tool_calls'])}".strip()
        if msg.get("role") == "tool":
            name = msg.get("name", "tool")
            tid = msg.get("tool_call_id", "")
            parts.append(f"TOOL({name or tid}): {text}")
        else:
            parts.append(f"{role}: {text}")
    return "\n\n".join(parts)


class Provider(ABC):
    """Abstract base class for AI providers."""
    
    openai_endpoint: str = ""
    provider_id: str = ""
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        """Return authentication headers for the provider."""
        return {}
    
    def _require_api_key(self) -> None:
        """Raise error if API key is not configured."""
        if not self.is_configured():
            raise RuntimeError(f"API key not configured for {self.__class__.__name__}")
    
    def is_configured(self) -> bool:
        """Check if provider is properly configured with API key."""
        return bool(getattr(self, 'api_key', None))
    
    def _canonical_provider_name(self) -> str:
        """Resolve canonical registry key for this provider instance."""
        if self.provider_id:
            return self.provider_id
        for key, cls in PROVIDER_REGISTRY.items():
            if isinstance(self, cls):
                return key
        return self.__class__.__name__.replace('Provider', '').lower()
    
    @abstractmethod
    async def execute(self, query: str) -> ProviderResponse:
        """Execute a query and return response."""
        pass
    
    @abstractmethod
    def estimate_cost(self, tokens: int) -> float:
        """Estimate cost for given token count."""
        pass
    
    async def execute_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> ProviderResponse:
        """Execute chat with full OpenAI message format."""
        if self.openai_endpoint:
            return await self._openai_chat(
                messages, tools=tools, tool_choice=tool_choice,
                temperature=temperature, max_tokens=max_tokens, model=model
            )
        prompt = _flatten_messages_to_text(messages)
        return await self.execute(prompt)
    
    async def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> AsyncIterator[Dict[str, Any]]:
        """Stream chat responses as normalized delta dicts."""
        if self.openai_endpoint:
            async for chunk in self._openai_stream(
                messages, tools=tools, tool_choice=tool_choice,
                temperature=temperature, max_tokens=max_tokens, model=model
            ):
                yield chunk
            return
        resp = await self.execute_chat(
            messages, tools=tools, tool_choice=tool_choice,
            temperature=temperature, max_tokens=max_tokens, model=model
        )
        if is_demo_response(resp):
            raise RuntimeError(f"{self._canonical_provider_name()}: demo mode response")
        yield {
            "content": resp.content,
            "tool_calls": resp.tool_calls,
            "finish_reason": resp.finish_reason,
            "model": resp.model,
            "usage": {
                "prompt_tokens": resp.prompt_tokens,
                "completion_tokens": resp.completion_tokens,
                "total_tokens": resp.tokens_used,
            },
        }
    
    def _mock_response(self, query: str, provider_name: str, model: str) -> ProviderResponse:
        """Return a helpful mock response when API key is not configured."""
        return ProviderResponse(
            content=(
                f"[{provider_name}] (Demo Mode - No API Key Configured)\n\n"
                f"Your query was classified and routed to {provider_name} ({model}), "
                f"but no API key is configured for this provider.\n\n"
                f"To enable real responses, add your API key to backend/.env:\n"
                f"  {provider_name.upper().replace(' ', '_')}_API_KEY=your_key_here\n\n"
                f"Your original query: \"{query}\""
            ),
            model=model,
            tokens_used=len(query.split()) * 2,
            cost=0.0,
            latency_ms=0.0,
            provider=provider_name,
            is_demo=True
        )
    
    async def _openai_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> ProviderResponse:
        """Shared OpenAI-compatible chat implementation."""
        target_model = model or self.model
        if not self.is_configured():
            sample = _extract_text_content(messages[-1].get('content')) if messages else ""
            return self._mock_response(
                sample,
                self.__class__.__name__.replace('Provider', '').replace('_', ' ').title(),
                target_model
            )
        
        start_time = time.time()
        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "temperature": temperature if temperature is not None else 0.7,
            "max_tokens": max_tokens or 2048,
        }
        if tools:
            payload["tools"] = tools
            if tool_choice is not None:
                payload["tool_choice"] = tool_choice
        
        timeout_sec = 60.0 if self._canonical_provider_name() == "ollama" else 15.0
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.openai_endpoint,
                headers={"Content-Type": "application/json", **self._auth_headers},
                json=payload,
                timeout=timeout_sec
            )
            response.raise_for_status()
            rl_headers = _capture_rate_limit_headers(response.headers)
            data = response.json()
        
        choice = data["choices"][0]
        msg = choice.get("message", {})
        content = msg.get("content") or ""
        tool_calls = msg.get("tool_calls")
        finish_reason = choice.get("finish_reason") or ("tool_calls" if tool_calls else "stop")
        usage = data.get("usage", {})
        tokens_used = usage.get("total_tokens", max(1, len(content.split()) * 2))
        canonical = self._canonical_provider_name()
        _record_provider_quota(canonical, tokens_used, rl_headers)
        
        latency = (time.time() - start_time) * 1000
        return ProviderResponse(
            content=content,
            model=data.get("model") or target_model,
            tokens_used=tokens_used,
            cost=self.estimate_cost(tokens_used),
            latency_ms=latency,
            provider=canonical,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            rate_limit_headers=rl_headers,
        )
    
    async def _openai_stream(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> AsyncIterator[Dict[str, Any]]:
        """Shared OpenAI-compatible streaming implementation."""
        target_model = model or self.model
        if not self.is_configured():
            raise RuntimeError(f"{self._canonical_provider_name()}: not configured (Demo Mode)")
        
        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "temperature": temperature if temperature is not None else 0.7,
            "max_tokens": max_tokens or 2048,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            if tool_choice is not None:
                payload["tool_choice"] = tool_choice
        
        timeout_sec = 60.0 if self._canonical_provider_name() == "ollama" else 15.0
        canonical = self._canonical_provider_name()
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                self.openai_endpoint,
                headers={"Content-Type": "application/json", **self._auth_headers},
                json=payload,
                timeout=timeout_sec
            ) as response:
                response.raise_for_status()
                rl_headers = _capture_rate_limit_headers(response.headers)
                stream_tokens = 0
                stream_chars = 0
                try:
                    async for raw_line in response.aiter_lines():
                        line = raw_line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            data = json.loads(data_str)
                        except Exception:
                            continue
                        if data.get("usage") and data["usage"].get("total_tokens"):
                            stream_tokens = int(data["usage"]["total_tokens"])
                        choices = data.get("choices") or []
                        if not choices:
                            if data.get("usage"):
                                yield {
                                    "content": None,
                                    "tool_calls": None,
                                    "finish_reason": None,
                                    "model": data.get("model") or target_model,
                                    "usage": data.get("usage"),
                                }
                            continue
                        delta = choices[0].get("delta", {})
                        if delta.get("content"):
                            stream_chars += len(delta["content"])
                        yield {
                            "content": delta.get("content"),
                            "tool_calls": delta.get("tool_calls"),
                            "finish_reason": choices[0].get("finish_reason"),
                            "model": data.get("model") or target_model,
                            "usage": data.get("usage")
                        }
                finally:
                    _record_provider_quota(canonical, stream_tokens or max(1, stream_chars // 4), rl_headers)


# ═══════════════════════════════════════════════════════════════════════════════
# TIER 1: TRULY FREE PROVIDERS - No Credit Card, No Expiry
# ═══════════════════════════════════════════════════════════════════════════════

class GoogleAIProvider(Provider):
    """Google AI Studio - Most generous free tier."""
    
    provider_id: str = "google_ai_studio"

    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("GOOGLE_AI_API_KEY", "")
        self.model = os.getenv("GOOGLE_AI_MODEL", "gemini-3.1-flash-lite")
        self.fallback_model = "gemini-3.1-flash-lite"
        self.rate_limit_rpm = 15
        self.rate_limit_rpd = 1500
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {}
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0
    
    def _translate_to_gemini_messages(self, messages: List[Dict[str, Any]]):
        """Translate OpenAI messages to Gemini contents and systemInstruction."""
        contents = []
        system_parts = []
        tool_id_to_name: Dict[str, str] = {}
        
        for msg in messages:
            role = msg.get("role", "user")
            text = _extract_text_content(msg.get("content"))
            
            if role in ("system", "developer"):
                if text:
                    system_parts.append(text)
            elif role == "assistant":
                parts = []
                if text:
                    parts.append({"text": text})
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function", {})
                    fn_name = fn.get("name", "")
                    if tc.get("id") and fn_name:
                        tool_id_to_name[tc["id"]] = fn_name
                    raw_args = fn.get("arguments", "{}")
                    try:
                        parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                    except Exception:
                        parsed_args = {"raw": raw_args}
                    parts.append({"functionCall": {"name": fn_name, "args": parsed_args}})
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                fn_name = msg.get("name") or tool_id_to_name.get(msg.get("tool_call_id", ""), "tool")
                try:
                    resp_obj = json.loads(text) if text.strip().startswith("{") else {"result": text}
                except Exception:
                    resp_obj = {"result": text}
                contents.append({
                    "role": "user",
                    "parts": [{"functionResponse": {"name": fn_name, "response": resp_obj}}]
                })
            else:
                contents.append({"role": "user", "parts": [{"text": text or " "}]})
        
        if not contents:
            contents = [{"role": "user", "parts": [{"text": " "}]}]
        system_instruction = "\n\n".join(system_parts) if system_parts else None
        return contents, system_instruction
    
    async def execute_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> ProviderResponse:
        target_model = model or self.model
        if not self.api_key:
            sample = _extract_text_content(messages[-1].get('content')) if messages else ""
            return self._mock_response(sample, "Google AI Studio", target_model)
        
        start_time = time.time()
        contents, system_instruction = self._translate_to_gemini_messages(messages)
        
        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": max_tokens or 2048,
                "temperature": temperature if temperature is not None else 0.7
            }
        }
        
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        
        if tools:
            def _clean_schema(node: Any) -> Any:
                if isinstance(node, dict):
                    return {k: _clean_schema(v) for k, v in node.items() if k not in ("$schema", "additionalProperties")}
                if isinstance(node, list):
                    return [_clean_schema(v) for v in node]
                return node
            payload["tools"] = [{"functionDeclarations": [
                {
                    "name": t["function"]["name"],
                    "description": t["function"].get("description", ""),
                    "parameters": _clean_schema(t["function"].get("parameters", {"type": "object", "properties": {}}))
                }
                for t in tools if isinstance(t, dict) and "function" in t
            ]}]
            if tool_choice == "required":
                payload["toolConfig"] = {"functionCallingConfig": {"mode": "ANY"}}
            elif tool_choice == "none":
                payload["toolConfig"] = {"functionCallingConfig": {"mode": "NONE"}}
            elif isinstance(tool_choice, dict) and tool_choice.get("function", {}).get("name"):
                payload["toolConfig"] = {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": [tool_choice["function"]["name"]]}}
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent?key={self.api_key}",
                json=payload,
                timeout=30.0
            )
            if (
                response.status_code in (403, 404, 429)
                and self.fallback_model
                and target_model != self.fallback_model
            ):
                target_model = self.fallback_model
                response = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent?key={self.api_key}",
                    json=payload,
                    timeout=30.0,
                )
            response.raise_for_status()
            rl_headers = _capture_rate_limit_headers(response.headers)
            data = response.json()
        
        candidates = data.get("candidates")
        if not candidates or not candidates[0].get("content"):
            raise Exception("Response blocked by safety settings or empty")
        
        parts = candidates[0]["content"].get("parts", [])
        text_chunks = [p["text"] for p in parts if isinstance(p, dict) and "text" in p]
        content = "\n".join(text_chunks)
        
        tool_calls = []
        for idx, p in enumerate(parts):
            if isinstance(p, dict) and "functionCall" in p:
                fc = p["functionCall"]
                tool_calls.append({
                    "id": f"call_gemini_{idx}_{fc.get('name', 'fn')}",
                    "type": "function",
                    "function": {
                        "name": fc.get("name", ""),
                        "arguments": json.dumps(fc.get("args", {})),
                    },
                })
        
        finish_reason = "tool_calls" if tool_calls else "stop"
        usage = data.get("usageMetadata", {})
        tokens_used = usage.get("totalTokens", max(1, len(content.split()) * 2))
        canonical = self._canonical_provider_name()
        _record_provider_quota(canonical, tokens_used, rl_headers)
        
        latency = (time.time() - start_time) * 1000
        return ProviderResponse(
            content=content,
            model=target_model,
            tokens_used=tokens_used,
            cost=0.0,
            latency_ms=latency,
            provider=canonical,
            tool_calls=tool_calls or None,
            finish_reason=finish_reason,
            prompt_tokens=usage.get("promptTokenCount", 0),
            completion_tokens=usage.get("candidatesTokenCount", 0),
            rate_limit_headers=rl_headers,
        )
    
    async def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None
    ) -> AsyncIterator[Dict[str, Any]]:
        if not self.api_key:
            raise RuntimeError("google_ai_studio: not configured (Demo Mode)")
        
        resp = await self.execute_chat(messages, tools, tool_choice, temperature, max_tokens, model)
        yield {
            "content": resp.content or None,
            "tool_calls": resp.tool_calls,
            "finish_reason": resp.finish_reason,
            "model": resp.model,
            "usage": {
                "prompt_tokens": resp.prompt_tokens,
                "completion_tokens": resp.completion_tokens,
                "total_tokens": resp.tokens_used,
            }
        }


class GoogleAIProProvider(GoogleAIProvider):
    """Google AI Studio Pro - Gemini 2.5 Pro with auto-fallback to Flash Lite."""

    provider_id: str = "google_ai_pro"

    def __init__(self, api_key: str = ""):
        super().__init__(api_key)
        self.model = os.getenv("GOOGLE_AI_PRO_MODEL", "gemini-2.5-pro")
        self.fallback_model = "gemini-3.1-flash-lite"
        self.rate_limit_rpm = 5
        self.rate_limit_rpd = 100


class GoogleVertexADCProvider(GoogleAIProvider):
    """Google Vertex AI (ADC) - Gemini 2.5 Pro with auto-fallback to Gemini 3.8 Flash."""

    name: str = "google_vertex_adc"
    display_name: str = "Google Vertex AI (ADC)"
    provider_id: str = "google_vertex_adc"

    def __init__(self, api_key: str = ""):
        self.api_key = api_key
        self.project = os.getenv("GOOGLE_CLOUD_PROJECT", "project-8ebc3708-403c-4547-914")
        self.location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
        self.model = os.getenv("GOOGLE_VERTEX_MODEL", "gemini-2.5-pro")
        self.fallback_model = os.getenv("GOOGLE_VERTEX_FALLBACK_MODEL", "gemini-3.8-flash")
        self.preview_fallback_model = os.getenv("GOOGLE_VERTEX_GLOBAL_FALLBACK", "gemini-3.1-pro-preview")
        self.rate_limit_rpm = 10
        self.rate_limit_rpd = 50

    def is_configured(self) -> bool:
        gac = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
        if gac and os.path.exists(gac):
            return True
        default_adc = os.path.expanduser("~/.config/gcloud/application_default_credentials.json")
        return os.path.exists(default_adc)

    def _build_client(self, location: str):
        from google import genai
        return genai.Client(vertexai=True, project=self.project, location=location)

    @staticmethod
    def _extract_status_code(exc: Exception) -> Optional[int]:
        code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        if isinstance(code, int):
            return code
        m = re.search(r"\b(401|402|403|404|410|412|429|500|502|503|504)\b", str(exc))
        return int(m.group(1)) if m else None

    async def execute_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None,
    ) -> ProviderResponse:
        target_model = model or self.model
        if not self.is_configured():
            sample = _extract_text_content(messages[-1].get("content")) if messages else ""
            return self._mock_response(sample, self.display_name, target_model)

        from google.genai import types

        contents, system_instruction = self._translate_to_gemini_messages(messages)
        config_kwargs: Dict[str, Any] = {
            "temperature": temperature if temperature is not None else 0.7,
            "max_output_tokens": max_tokens or 2048,
        }
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction

        if tools:
            def _clean_schema(node: Any) -> Any:
                if isinstance(node, dict):
                    return {k: _clean_schema(v) for k, v in node.items() if k not in ("$schema", "additionalProperties")}
                if isinstance(node, list):
                    return [_clean_schema(v) for v in node]
                return node

            decls = [
                types.FunctionDeclaration(
                    name=t["function"]["name"],
                    description=t["function"].get("description", ""),
                    parameters=_clean_schema(t["function"].get("parameters", {"type": "object", "properties": {}})),
                )
                for t in tools
                if isinstance(t, dict) and "function" in t
            ]
            if decls:
                config_kwargs["tools"] = [types.Tool(function_declarations=decls)]

        gen_config = types.GenerateContentConfig(**config_kwargs)

        attempts: List[tuple[str, str]] = [(self.location, target_model)]
        if self.fallback_model and target_model != self.fallback_model:
            attempts.append((self.location, self.fallback_model))
        if self.preview_fallback_model and (self.location != "global" or target_model != self.preview_fallback_model):
            attempts.append(("global", self.preview_fallback_model))

        start_time = time.time()
        last_exc: Optional[Exception] = None
        last_code: Optional[int] = None
        used_model = target_model
        response_obj = None

        for idx, (loc, mdl) in enumerate(attempts):
            try:
                def _call_sync():
                    client = self._build_client(loc)
                    return client.models.generate_content(
                        model=mdl,
                        contents=contents,
                        config=gen_config,
                    )

                response_obj = await asyncio.wait_for(asyncio.to_thread(_call_sync), timeout=20.0)
                used_model = mdl
                break
            except Exception as exc:
                last_exc = exc
                last_code = self._extract_status_code(exc)
                if last_code in (403, 404, 429) and idx + 1 < len(attempts):
                    continue
                if last_code is not None:
                    req = httpx.Request("POST", f"https://aiplatform.googleapis.com/models/{mdl}")
                    resp = httpx.Response(last_code, request=req, text=str(exc)[:300])
                    raise httpx.HTTPStatusError(str(exc), request=req, response=resp) from exc
                raise

        if response_obj is None:
            if last_exc:
                raise last_exc
            raise RuntimeError("Vertex AI ADC returned empty response")

        content = getattr(response_obj, "text", None) or ""
        tool_calls = []
        raw_fcs = getattr(response_obj, "function_calls", None) or []
        for idx, fc in enumerate(raw_fcs):
            fc_name = getattr(fc, "name", "")
            fc_args = getattr(fc, "args", {}) or {}
            tool_calls.append({
                "id": f"call_vertex_{idx}_{fc_name or 'fn'}",
                "type": "function",
                "function": {"name": fc_name, "arguments": json.dumps(dict(fc_args))},
            })

        usage_meta = getattr(response_obj, "usage_metadata", None)
        prompt_tok = int(getattr(usage_meta, "prompt_token_count", 0) or 0)
        comp_tok = int(getattr(usage_meta, "candidates_token_count", 0) or 0)
        tokens_used = int(getattr(usage_meta, "total_token_count", 0) or (prompt_tok + comp_tok) or max(1, len(content.split()) * 2))
        _record_provider_quota("google_vertex_adc", tokens_used, {})

        latency = (time.time() - start_time) * 1000
        return ProviderResponse(
            content=content,
            model=used_model,
            tokens_used=tokens_used,
            cost=0.0,
            latency_ms=latency,
            provider="google_vertex_adc",
            tool_calls=tool_calls or None,
            finish_reason="tool_calls" if tool_calls else "stop",
            prompt_tokens=prompt_tok,
            completion_tokens=comp_tok,
            rate_limit_headers={},
        )

    async def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        model: Optional[str] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        if not self.is_configured():
            raise RuntimeError("google_vertex_adc: ADC credentials not configured")
        resp = await self.execute_chat(messages, tools, tool_choice, temperature, max_tokens, model)
        yield {
            "content": resp.content or None,
            "tool_calls": resp.tool_calls,
            "finish_reason": resp.finish_reason,
            "model": resp.model,
            "usage": {
                "prompt_tokens": resp.prompt_tokens,
                "completion_tokens": resp.completion_tokens,
                "total_tokens": resp.tokens_used,
            },
        }


class GroqProvider(Provider):
    """Groq - Fastest inference (300+ tok/s via LPU)."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        self.model = os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b')
        self.rate_limit_rpm = 30
        self.rate_limit_rpd = 14_400
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.groq.com/openai/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class OpenRouterFreeProvider(Provider):
    """OpenRouter Free - 28+ free models aggregated."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        self.model = os.getenv('OPENROUTER_MODEL', 'nvidia/nemotron-3-ultra-550b-a55b:free')
        self.rate_limit_rpm = 20
        self.rate_limit_rpd = 1_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://ai-query-router.com",
            "X-Title": "AI Query Router"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://openrouter.ai/api/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class MistralProvider(Provider):
    """Mistral AI - 1B tokens/month free, excellent for code."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("MISTRAL_API_KEY", "")
        self.model = "codestral-latest"
        self.rate_limit_rpm = 2
        self.rate_limit_rpd = 1_000_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.mistral.ai/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class CerebrasProvider(Provider):
    """Cerebras - Wafer-scale hardware, extremely fast."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("CEREBRAS_API_KEY", "")
        self.model = "gpt-oss-120b"
        self.rate_limit_rpm = 30
        self.rate_limit_rpd = 1_000_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.cerebras.ai/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class CloudflareWorkersAIProvider(Provider):
    """Cloudflare Workers AI - Edge inference, 10K neurons/day."""
    
    def __init__(self, api_key: str = "", account_id: str = ""):
        self.api_key = api_key or os.getenv("CLOUDFLARE_API_KEY", "")
        self.account_id = account_id or os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
        self.model = "@cf/meta/llama-3.1-8b-instruct"
        self.rate_limit_rpm = 100
        self.rate_limit_rpd = 10_000
    
    def is_configured(self) -> bool:
        return bool(self.api_key) and bool(self.account_id)
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    async def execute(self, query: str) -> ProviderResponse:
        if not self.is_configured():
            return self._mock_response(query, "Cloudflare Workers AI", self.model)
        
        start_time = time.time()
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{self.model}",
                headers=self._auth_headers,
                json={"messages": [{"role": "user", "content": query}]},
                timeout=30.0
            )
            response.raise_for_status()
            data = response.json()
        
        content = data["result"]["response"]
        tokens_used = len(query.split()) * 2
        
        latency = (time.time() - start_time) * 1000
        return ProviderResponse(
            content=content,
            model=self.model,
            tokens_used=tokens_used,
            cost=0.0,
            latency_ms=latency,
            provider="cloudflare_workers_ai"
        )
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class HuggingFaceProvider(Provider):
    """Hugging Face - 300+ community models, serverless."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("HUGGINGFACE_API_KEY", "")
        self.model = "meta-llama/Llama-3.1-8B-Instruct"
        self.rate_limit_rpm = 10
        self.rate_limit_rpd = 1_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}
    
    @property
    def openai_endpoint(self) -> str:
        return "https://router.huggingface.co/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class NVIDIANIMProvider(Provider):
    """NVIDIA NIM - 1,000 free credits, up to 5,000."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("NVIDIA_API_KEY", "")
        self.model = os.getenv('NVIDIA_MODEL', 'nvidia/nemotron-3-ultra-550b-a55b')
        self.rate_limit_rpm = 40
        self.rate_limit_rpd = 1_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://integrate.api.nvidia.com/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class SambaNovaProvider(Provider):
    """SambaNova - Free tier + $5 credits, fast RDU hardware."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("SAMBANOVA_API_KEY", "")
        self.model = "Meta-Llama-3.3-70B-Instruct"
        self.rate_limit_rpm = 10
        self.rate_limit_rpd = 100_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.sambanova.ai/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class FireworksAIProvider(Provider):
    """Fireworks AI - 10 RPM free, fast optimized inference."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("FIREWORKS_API_KEY", "")
        self.model = "accounts/fireworks/models/llama-v3p3-70b-instruct"
        self.rate_limit_rpm = 10
        self.rate_limit_rpd = 1_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.fireworks.ai/inference/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# TIER 2: TRIAL CREDIT PROVIDERS
# ═══════════════════════════════════════════════════════════════════════════════

class XAIProvider(Provider):
    """xAI (Grok) - $25 signup credits, 2M token context."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("XAI_API_KEY", "")
        self.model = "grok-4"
        self.rate_limit_rpm = 20
        self.rate_limit_rpd = 1_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.x.ai/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return (tokens / 1_000_000) * 0.003


class DeepSeekProvider(Provider):
    """DeepSeek - 5M free tokens, then ultra-cheap."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("DEEPSEEK_API_KEY", "")
        self.model = "deepseek-chat"
        self.rate_limit_rpm = 20
        self.rate_limit_rpd = 10_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.deepseek.com/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return (tokens / 1_000_000) * 0.14


class OpenAIProvider(Provider):
    """OpenAI - $5 trial credits."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.model = "gpt-4o-mini"
        self.rate_limit_rpm = 3
        self.rate_limit_rpd = 200
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.openai.com/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return (tokens / 1000) * 0.00015


class AnthropicProvider(Provider):
    """Anthropic (Claude) - $5 trial credits."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        self.model = "claude-3-5-haiku-20241022"
        self.rate_limit_rpm = 5
        self.rate_limit_rpd = 100
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json"
        }
    
    messages_endpoint: str = "https://api.anthropic.com/v1/messages"
    
    async def execute(self, query: str) -> ProviderResponse:
        if not self.api_key:
            return self._mock_response(query, "Anthropic", self.model)
        
        start_time = time.time()
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.messages_endpoint,
                headers=self._auth_headers,
                json={
                    "model": self.model,
                    "max_tokens": 1024,
                    "messages": [{"role": "user", "content": query}]
                },
                timeout=30.0
            )
            response.raise_for_status()
            data = response.json()
        
        content = data["content"][0]["text"]
        usage = data.get("usage", {})
        tokens_used = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
        
        latency = (time.time() - start_time) * 1000
        return ProviderResponse(
            content=content,
            model=self.model,
            tokens_used=tokens_used,
            cost=self.estimate_cost(tokens_used),
            latency_ms=latency,
            provider="anthropic"
        )
    
    def estimate_cost(self, tokens: int) -> float:
        return (tokens / 1000) * 0.00025


class TogetherAIProvider(Provider):
    """Together AI - $5 free credit, 200+ models."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("TOGETHER_API_KEY", "")
        self.model = "meta-llama/Meta-Llama-3.3-70B-Instruct-Turbo"
        self.rate_limit_rpm = 20
        self.rate_limit_rpd = 1_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.together.xyz/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return (tokens / 1000) * 0.0006


class AI21LabsProvider(Provider):
    """AI21 Labs - $10 credits for 3 months."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("AI21_API_KEY", "")
        self.model = "jamba-1.5-large"
        self.rate_limit_rpm = 200
        self.rate_limit_rpd = 10_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.ai21.com/studio/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return (tokens / 1000) * 0.0008


# ═══════════════════════════════════════════════════════════════════════════════
# TIER 3: AGGREGATOR PROVIDERS
# ═══════════════════════════════════════════════════════════════════════════════

class FreeTheAiProvider(Provider):
    """FreeTheAi - 60+ free models, OpenAI-compatible."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("FREETHEAI_API_KEY", "")
        self.model = "kai/default"
        self.rate_limit_rpm = 60
        self.rate_limit_rpd = 1_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.freetheai.com/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


class ZeroLimitAIProvider(Provider):
    """ZeroLimitAI - Auto-routing to best free model daily."""
    
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("ZEROLIMITAI_API_KEY", "")
        self.model = "auto"
        self.rate_limit_rpm = 60
        self.rate_limit_rpd = 2_000
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    @property
    def openai_endpoint(self) -> str:
        return "https://api.zerolimitai.com/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# TIER 4: SELF-HOSTED PROVIDERS
# ═══════════════════════════════════════════════════════════════════════════════

class OllamaProvider(Provider):
    """Ollama - Unlimited local inference."""
    
    def __init__(self, api_key: str = "", base_url: str = "http://localhost:11434"):
        self.api_key = api_key
        self.base_url = base_url or os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434')
        self.model = os.getenv('OLLAMA_MODEL', 'qwen2.5:14b')
    
    def is_configured(self) -> bool:
        return True
    
    @property
    def _auth_headers(self) -> Dict[str, str]:
        return {}
    
    @property
    def openai_endpoint(self) -> str:
        return f"{self.base_url}/v1/chat/completions"
    
    async def execute(self, query: str) -> ProviderResponse:
        return await self.execute_chat([{"role": "user", "content": query}])
    
    def estimate_cost(self, tokens: int) -> float:
        return 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# PROVIDER REGISTRY
# ═══════════════════════════════════════════════════════════════════════════════

PROVIDER_ALIASES = {
    "google_ai": "google_ai_studio",
    "gemini_pro": "google_ai_pro",
    "vertex": "google_vertex_adc",
    "vertex_ai": "google_vertex_adc",
    "openrouter": "openrouter_free",
    "nvidia": "nvidia_nim",
    "cloudflare": "cloudflare_workers_ai",
    "fireworks": "fireworks_ai",
    "together": "together_ai",
    "ai21": "ai21_labs"
}

PROVIDER_REGISTRY = {
    # Tier 1: Truly Free / ADC
    "google_vertex_adc": GoogleVertexADCProvider,
    "google_ai_studio": GoogleAIProvider,
    "google_ai_pro": GoogleAIProProvider,
    "groq": GroqProvider,
    "openrouter_free": OpenRouterFreeProvider,
    "mistral": MistralProvider,
    "cerebras": CerebrasProvider,
    "cloudflare_workers_ai": CloudflareWorkersAIProvider,
    "huggingface": HuggingFaceProvider,
    "nvidia_nim": NVIDIANIMProvider,
    "sambanova": SambaNovaProvider,
    "fireworks_ai": FireworksAIProvider,
    
    # Tier 2: Trial Credits
    "xai": XAIProvider,
    "deepseek": DeepSeekProvider,
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "together_ai": TogetherAIProvider,
    "ai21_labs": AI21LabsProvider,
    
    # Tier 3: Aggregators
    "freetheai": FreeTheAiProvider,
    "zerolimitai": ZeroLimitAIProvider,
    
    # Tier 4: Self-Hosted
    "ollama": OllamaProvider,
}


def resolve_provider_name(name: str) -> str:
    """Resolve provider name from alias or return as-is."""
    return PROVIDER_ALIASES.get(name, name)


def get_provider(name: str, api_key: str = "") -> Provider:
    """Get provider by name."""
    resolved_name = resolve_provider_name(name)
    provider_class = PROVIDER_REGISTRY.get(resolved_name)
    if not provider_class:
        raise ValueError(f"Unknown provider: {name}")
    return provider_class(api_key)


def get_configured_providers(include_ollama: bool = True) -> Set[str]:
    """Return canonical names of providers that have credentials (or local Ollama)."""
    configured: Set[str] = set()
    for name in PROVIDER_REGISTRY:
        if name == "ollama" and not include_ollama:
            continue
        try:
            if get_provider(name).is_configured():
                configured.add(name)
        except Exception:
            continue
    return configured


def get_all_free_providers() -> Dict[str, Provider]:
    """Get all providers that don't require credit card."""
    free_provider_names = [
        "google_ai_studio", "groq", "openrouter_free", "mistral",
        "cerebras", "cloudflare_workers_ai", "huggingface", "nvidia_nim",
        "sambanova", "fireworks_ai", "xai", "deepseek",
        "freetheai", "zerolimitai", "ollama"
    ]
    return {name: get_provider(name) for name in free_provider_names}


def get_tier1_free_providers() -> Dict[str, Provider]:
    """Get only Tier 1 truly free providers (no credit card, no expiry)."""
    tier1_names = [
        "google_ai_studio", "groq", "openrouter_free", "mistral",
        "cerebras", "cloudflare_workers_ai", "huggingface", "nvidia_nim",
        "sambanova", "fireworks_ai"
    ]
    return {name: get_provider(name) for name in tier1_names}


def get_provider_by_use_case(use_case: str) -> List[str]:
    """Get recommended providers for a specific use case."""
    recommendations = {
        "general": ["google_ai_studio", "groq", "openrouter_free"],
        "speed": ["groq", "cerebras", "cloudflare_workers_ai"],
        "quality": ["google_ai_studio", "xai", "anthropic", "openai"],
        "coding": ["mistral", "groq", "cerebras", "nvidia_nim"],
        "unlimited": ["ollama", "lm_studio", "vllm"],
        "budget": ["google_ai_studio", "groq", "deepseek"],
        "multilingual": ["google_ai_studio", "mistral", "openrouter_free"]
    }
    return recommendations.get(use_case, ["google_ai_studio", "groq"])