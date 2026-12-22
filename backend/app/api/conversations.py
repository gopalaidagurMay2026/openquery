"""
Conversation API endpoints.
Manages conversation sessions and history.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
import uuid

from app.services.conversation_memory import get_conversation_memory, Message

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class CreateConversationRequest(BaseModel):
    title: str | None = None


class ConversationMessage(BaseModel):
    role: str
    content: str
    provider: str | None = None
    model: str | None = None


class ConversationResponse(BaseModel):
    id: str
    title: str
    messages: list[ConversationMessage]
    total_messages: int
    summary: str | None = None


class ConversationListResponse(BaseModel):
    conversations: list[ConversationResponse]
    total: int


# In-memory conversation store (persisted via query DB already)
_conversations: dict[str, dict] = {}


@router.post("", response_model=ConversationResponse)
async def create_conversation(request: CreateConversationRequest | None = None):
    """Create a new conversation."""
    conv_id = str(uuid.uuid4())
    title = request.title if request else f"Conversation {conv_id[:8]}"

    _conversations[conv_id] = {
        "id": conv_id,
        "title": title,
        "created_at": uuid.uuid4().time,  # rough timestamp
    }

    return ConversationResponse(
        id=conv_id,
        title=title,
        messages=[],
        total_messages=0,
    )


@router.get("", response_model=ConversationListResponse)
async def list_conversations():
    """List all conversations."""
    memory = get_conversation_memory()
    convs = []
    for conv_id, conv_data in _conversations.items():
        messages = memory.get_messages(conv_id)
        ctx = memory.build_context(conv_id)
        convs.append(ConversationResponse(
            id=conv_id,
            title=conv_data["title"],
            messages=[
                ConversationMessage(
                    role=m.role,
                    content=m.content,
                    provider=m.provider,
                    model=m.model,
                )
                for m in messages
            ],
            total_messages=len(messages),
            summary=ctx.summary if ctx.summary else None,
        ))

    return ConversationListResponse(
        conversations=convs,
        total=len(convs),
    )


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(conversation_id: str):
    """Get a specific conversation with all messages."""
    if conversation_id not in _conversations:
        raise HTTPException(status_code=404, detail="Conversation not found")

    memory = get_conversation_memory()
    messages = memory.get_messages(conversation_id)
    ctx = memory.build_context(conversation_id)
    conv_data = _conversations[conversation_id]

    return ConversationResponse(
        id=conversation_id,
        title=conv_data["title"],
        messages=[
            ConversationMessage(
                role=m.role,
                content=m.content,
                provider=m.provider,
                model=m.model,
            )
            for m in messages
        ],
        total_messages=len(messages),
        summary=ctx.summary if ctx.summary else None,
    )


@router.get("/{conversation_id}/stats")
async def get_conversation_stats(conversation_id: str):
    """Get stats for a conversation (token usage, compression ratio)."""
    memory = get_conversation_memory()
    return memory.get_stats(conversation_id)


@router.delete("/{conversation_id}")
async def delete_conversation(conversation_id: str):
    """Delete a conversation."""
    if conversation_id in _conversations:
        del _conversations[conversation_id]
    # Also clear from memory
    memory = get_conversation_memory()
    if conversation_id in memory._conversations:
        del memory._conversations[conversation_id]
    if conversation_id in memory._summaries:
        del memory._summaries[conversation_id]
    return {"status": "deleted"}
