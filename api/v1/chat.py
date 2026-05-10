"""
api/v1/chat.py
Chatbot endpoints with SSE streaming, session management, check-ins.
"""
from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from core.dependencies import get_current_user
from models.chat import ChatMessage, ChatSession, CheckIn
from schemas.chat import (
    ChatMessageRequest,
    ChatMessageResponse,
    ChatSessionResponse,
    CheckInCreate,
    CheckInResponse,
)
from services import chatbot_service

router = APIRouter(prefix="/chat", tags=["Chatbot"])


@router.post("/message", response_class=StreamingResponse)
async def send_message(
    body: ChatMessageRequest,
    current_user=Depends(get_current_user),
) -> StreamingResponse:
    """
    Send a message to the AI chatbot.
    Returns a Server-Sent Events stream of response chunks.

    SSE format:
        data: {"delta": "...", "done": false}
        data: {"delta": "", "done": true, "actions": [...]}
    """
    # Get or create session
    session = await chatbot_service.get_or_create_session(
        user_id=current_user.id,
        session_id=body.session_id,
    )

    # Save user message
    await chatbot_service.save_user_message(
        session_id=session.id,
        user_id=current_user.id,
        content=body.message,
    )

    return StreamingResponse(
        chatbot_service.stream_chat_response(
            user_id=current_user.id,
            session_id=session.id,
            user_message=body.message,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Session-Id": str(session.id),
        },
    )


@router.get("/sessions", response_model=List[ChatSessionResponse])
async def list_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    current_user=Depends(get_current_user),
) -> List[ChatSessionResponse]:
    """List chat sessions for the current user."""
    sessions = await ChatSession.find(
        ChatSession.user_id == current_user.id,
        ChatSession.is_deleted == False,  # noqa: E712
    ).sort(-ChatSession.last_message_at).limit(limit).to_list()

    return [
        ChatSessionResponse(
            id=s.id, user_id=s.user_id, title=s.title,
            is_active=s.is_active, message_count=s.message_count,
            last_message_at=s.last_message_at, created_at=s.created_at,
        )
        for s in sessions
    ]


@router.get("/sessions/{session_id}/messages", response_model=List[ChatMessageResponse])
async def get_session_messages(
    session_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(get_current_user),
) -> List[ChatMessageResponse]:
    """Get messages for a specific chat session."""
    messages = await ChatMessage.find(
        ChatMessage.session_id == UUID(session_id),
        ChatMessage.user_id == current_user.id,
        ChatMessage.is_deleted == False,  # noqa: E712
    ).sort(ChatMessage.created_at).limit(limit).to_list()

    return [
        ChatMessageResponse(
            id=m.id, session_id=m.session_id, role=m.role,
            content=m.content, intent=m.intent, actions=m.actions,
            created_at=m.created_at,
        )
        for m in messages
    ]


@router.delete("/sessions/{session_id}", status_code=200)
async def delete_session(
    session_id: str,
    current_user=Depends(get_current_user),
) -> dict:
    """Soft-delete a chat session."""
    from datetime import datetime
    session = await ChatSession.find_one(
        ChatSession.id == UUID(session_id),
        ChatSession.user_id == current_user.id,
    )
    if session:
        session.is_deleted = True
        session.deleted_at = datetime.utcnow()
        await session.save()
    return {"message": "Session deleted successfully"}


@router.post("/check-in", response_model=CheckInResponse, status_code=201)
async def create_check_in(
    body: CheckInCreate,
    current_user=Depends(get_current_user),
) -> CheckInResponse:
    """Submit a daily mood/wellness check-in."""
    check_in = CheckIn(user_id=current_user.id, **body.model_dump())
    await check_in.insert()

    # Publish reward event for check-in
    from core.redis import publish_event
    import json
    await publish_event("rewards:events", json.dumps({
        "user_id": str(current_user.id),
        "event_type": "daily_checkin",
        "metadata": {"mood": body.mood},
    }))

    return CheckInResponse(
        id=check_in.id, user_id=check_in.user_id, mood=check_in.mood,
        energy_level=check_in.energy_level, stress_level=check_in.stress_level,
        sleep_hours=check_in.sleep_hours, notes=check_in.notes,
        checked_in_at=check_in.checked_in_at,
    )


@router.get("/check-ins", response_model=List[CheckInResponse])
async def list_check_ins(
    limit: int = Query(default=30, ge=1, le=100),
    current_user=Depends(get_current_user),
) -> List[CheckInResponse]:
    """List recent check-ins."""
    check_ins = await CheckIn.find(
        CheckIn.user_id == current_user.id,
        CheckIn.is_deleted == False,  # noqa: E712
    ).sort(-CheckIn.checked_in_at).limit(limit).to_list()

    return [
        CheckInResponse(
            id=c.id, user_id=c.user_id, mood=c.mood,
            energy_level=c.energy_level, stress_level=c.stress_level,
            sleep_hours=c.sleep_hours, notes=c.notes,
            checked_in_at=c.checked_in_at,
        )
        for c in check_ins
    ]
