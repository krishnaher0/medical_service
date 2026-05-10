from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import ConfigDict, Field
from pymongo import ASCENDING, DESCENDING, IndexModel


class ChatSession(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    title: Optional[str] = None
    is_active: bool = True
    message_count: int = 0
    last_message_at: Optional[datetime] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "chat_sessions"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("last_message_at", DESCENDING)]),
        ]


class ChatMessage(Document):
    model_config = ConfigDict(protected_namespaces=())

    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    session_id: UUID
    user_id: UUID
    role: Literal["user", "assistant", "system"]
    content: str
    intent: Optional[Literal[
        "symptom_query", "medication_question", "emotional_support",
        "goal_setting", "emergency", "general",
    ]] = None
    actions: List[Dict[str, Any]] = Field(default_factory=list)
    tokens_used: Optional[int] = None
    model_used: Optional[str] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "chat_messages"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("session_id", ASCENDING), ("created_at", ASCENDING)]),
            IndexModel([("user_id", ASCENDING)]),
        ]


class CheckIn(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: UUID
    mood: Literal["great", "good", "okay", "bad", "terrible"]
    energy_level: Optional[int] = None
    stress_level: Optional[int] = None
    sleep_hours: Optional[float] = None
    notes: Optional[str] = None
    checked_in_at: datetime = Field(default_factory=datetime.utcnow)
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "check_ins"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("user_id", ASCENDING)]),
            IndexModel([("user_id", ASCENDING), ("checked_in_at", DESCENDING)]),
        ]
