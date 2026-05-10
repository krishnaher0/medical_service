"""
schemas/chat.py
Pydantic v2 schemas for chatbot sessions, messages, check-ins.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ChatSessionResponse(BaseModel):
    id: UUID
    user_id: UUID
    title: Optional[str] = None
    is_active: bool
    message_count: int
    last_message_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatMessageRequest(BaseModel):
    session_id: Optional[UUID] = None  # None = create new session
    message: str = Field(..., min_length=1, max_length=4000)


class ChatMessageResponse(BaseModel):
    id: UUID
    session_id: UUID
    role: str
    content: str
    intent: Optional[str] = None
    actions: List[Dict[str, Any]]
    created_at: datetime

    model_config = {"from_attributes": True}


class SSEChunk(BaseModel):
    delta: str
    done: bool
    actions: List[Dict[str, Any]] = Field(default_factory=list)


class CheckInCreate(BaseModel):
    mood: Literal["great", "good", "okay", "bad", "terrible"]
    energy_level: Optional[int] = Field(None, ge=1, le=10)
    stress_level: Optional[int] = Field(None, ge=1, le=10)
    sleep_hours: Optional[float] = Field(None, ge=0, le=24)
    notes: Optional[str] = None


class CheckInResponse(BaseModel):
    id: UUID
    user_id: UUID
    mood: str
    energy_level: Optional[int] = None
    stress_level: Optional[int] = None
    sleep_hours: Optional[float] = None
    notes: Optional[str] = None
    checked_in_at: datetime

    model_config = {"from_attributes": True}
