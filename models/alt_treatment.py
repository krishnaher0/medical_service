from __future__ import annotations
from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID, uuid4
from beanie import Document, before_event
from beanie.odm.actions import Replace, Save
from pydantic import Field
from pymongo import ASCENDING, IndexModel


class AltTreatment(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    name: str
    category: Literal["herbal", "homeopathy", "ayurveda", "acupuncture", "yoga", "meditation", "naturopathy", "other"]
    description: str
    benefits: List[str] = Field(default_factory=list)
    contraindications: List[str] = Field(default_factory=list)
    evidence_level: Literal["anecdotal", "limited", "moderate", "strong"] = "anecdotal"
    references: List[str] = Field(default_factory=list)
    is_verified: bool = False
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "alt_treatments"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [
            IndexModel([("name", ASCENDING)]),
            IndexModel([("category", ASCENDING)]),
            IndexModel([("name", "text"), ("description", "text"), ("benefits", "text")]),
        ]


class SymptomTreatmentMap(Document):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    symptom: str
    treatment_ids: List[UUID] = Field(default_factory=list)
    relevance_scores: List[float] = Field(default_factory=list)

    @before_event(Replace, Save)
    def update_timestamp(self) -> None:
        self.updated_at = datetime.utcnow()

    class Settings:
        name = "symptom_treatment_maps"
        use_state_management = True
        bson_encoders = {UUID: str}
        indexes = [IndexModel([("symptom", ASCENDING)], unique=True)]
