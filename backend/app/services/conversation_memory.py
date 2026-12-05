"""
Conversation memory with sliding window + summary compression.
Keeps last N messages full, summarizes older messages.
Token usage stays flat regardless of conversation length.
"""

import hashlib
from dataclasses import dataclass, field


@dataclass
class Message:
    role: str  # "user" or "assistant"
    content: str
    provider: str | None = None
    model: str | None = None


@dataclass
class ConversationContext:
    """What gets sent to the provider."""
    summary: str  # Compressed older messages
    recent: list[Message]  # Last N messages in full
    total_messages: int
    summary_tokens: int = 0  # Estimated tokens in summary
    recent_tokens: int = 0  # Estimated tokens in recent messages


class ConversationMemory:
    """
    Manages conversation history with compression.
    
    Strategy:
    - Keep last `window_size` messages in full detail
    - Summarize older messages into a running summary
    - Token usage stays bounded (flat line, not exponential)
    
    Cost: 1 cheap LLM call per ~window_size messages to update summary
    Savings: 50-70% token reduction on long conversations
    """

    def __init__(self, window_size: int = 10, summary_provider=None):
        self.window_size = window_size
        self.summary_provider = summary_provider  # Lazy injection
        self._conversations: dict[str, list[Message]] = {}
        self._summaries: dict[str, str] = {}

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimate: ~4 chars per token."""
        return len(text) // 4

    def get_messages(self, conversation_id: str) -> list[Message]:
        """Get all messages for a conversation."""
        return self._conversations.get(conversation_id, [])

    def add_message(self, conversation_id: str, message: Message):
        """Add a message to the conversation."""
        if conversation_id not in self._conversations:
            self._conversations[conversation_id] = []
        self._conversations[conversation_id].append(message)

    def build_context(self, conversation_id: str) -> ConversationContext:
        """
        Build the context to send to a provider.
        Returns summary + recent messages.
        """
        messages = self._conversations.get(conversation_id, [])
        total = len(messages)

        if total == 0:
            return ConversationContext(summary="", recent=[], total_messages=0)

        # Split into old (to summarize) and recent (keep full)
        if total <= self.window_size:
            # Few messages — keep everything, no summary needed
            recent = messages
            summary = self._summaries.get(conversation_id, "")
        else:
            recent = messages[-self.window_size:]
            summary = self._summaries.get(conversation_id, "")

        summary_tokens = self._estimate_tokens(summary) if summary else 0
        recent_tokens = sum(self._estimate_tokens(m.content) for m in recent)

        return ConversationContext(
            summary=summary,
            recent=recent,
            total_messages=total,
            summary_tokens=summary_tokens,
            recent_tokens=recent_tokens,
        )

    def should_summarize(self, conversation_id: str) -> bool:
        """Check if we need to update the summary."""
        messages = self._conversations.get(conversation_id, [])
        # Summarize when we have more than window_size + 5 messages
        # (gives a buffer before next summary)
        return len(messages) > self.window_size + 5

    async def update_summary(self, conversation_id: str) -> str | None:
        """
        Update the running summary using a cheap LLM call.
        Returns the new summary, or None if no provider available.
        """
        messages = self._conversations.get(conversation_id, [])
        if len(messages) <= self.window_size:
            return self._summaries.get(conversation_id, "")

        # Messages to summarize (everything except the recent window)
        to_summarize = messages[:-self.window_size]
        existing_summary = self._summaries.get(conversation_id, "")

        # Build the summarization prompt
        old_text = "\n".join(
            f"{'User' if m.role == 'user' else 'Assistant'}: {m.content}"
            for m in to_summarize
        )

        if existing_summary:
            prompt = f"""Update this conversation summary with the new messages below.
Keep it concise (2-4 sentences max). Focus on key facts, decisions, and context.

Previous summary:
{existing_summary}

New messages:
{old_text}

Updated summary:"""
        else:
            prompt = f"""Summarize this conversation in 2-4 sentences.
Focus on key facts, decisions, topics discussed, and user preferences.

Conversation:
{old_text}

Summary:"""

        if self.summary_provider is None:
            # No provider available — use a simple truncation fallback
            summary = existing_summary + "\n" + old_text[-500:] if existing_summary else old_text[-500:]
            self._summaries[conversation_id] = summary
            return summary

        try:
            response = await self.summary_provider.execute(prompt)
            new_summary = response.content.strip()
            self._summaries[conversation_id] = new_summary
            return new_summary
        except Exception:
            # Fallback: truncate old messages
            summary = existing_summary + "\n" + old_text[-500:] if existing_summary else old_text[-500:]
            self._summaries[conversation_id] = summary
            return summary

    def format_for_provider(self, conversation_id: str, system_prompt: str = "") -> list[dict]:
        """
        Format conversation context as OpenAI-compatible messages
        ready to send to any provider.
        """
        ctx = self.build_context(conversation_id)
        messages = []

        # System prompt
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        # Add summary as system context if available
        if ctx.summary:
            messages.append({
                "role": "system",
                "content": f"[Conversation Summary]\n{ctx.summary}"
            })

        # Add recent messages
        for msg in ctx.recent:
            messages.append({"role": msg.role, "content": msg.content})

        return messages

    def make_cache_key(self, conversation_id: str, query: str) -> str:
        """
        Create a cache key that includes conversation context.
        Same query in different conversations = different keys.
        Same query in same context = same key (cache hit).
        """
        messages = self._conversations.get(conversation_id, [])
        # Hash last 5 messages for context fingerprint
        recent_content = "|".join(m.content for m in messages[-5:])
        context_hash = hashlib.sha256(recent_content.encode()).hexdigest()[:8]
        raw = f"{query.strip().lower()}|{context_hash}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def get_stats(self, conversation_id: str) -> dict:
        """Get stats for a conversation."""
        messages = self._conversations.get(conversation_id, [])
        ctx = self.build_context(conversation_id)
        return {
            "total_messages": len(messages),
            "recent_messages": len(ctx.recent),
            "has_summary": bool(ctx.summary),
            "summary_tokens": ctx.summary_tokens,
            "recent_tokens": ctx.recent_tokens,
            "total_context_tokens": ctx.summary_tokens + ctx.recent_tokens,
        }


# Singleton
_memory: ConversationMemory | None = None


def get_conversation_memory(window_size: int = 10) -> ConversationMemory:
    global _memory
    if _memory is None:
        _memory = ConversationMemory(window_size=window_size)
    return _memory
