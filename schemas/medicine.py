"""
schemas/medicine.py
Pydantic v2 schemas for medicine, OCR scan, dose logs, reminders.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class MedicineResponse(BaseModel):
    id: UUID
    name: str
    generic_name: Optional[str] = None
    brand_names: List[str]
    drug_class: Optional[str] = None
    dosage_forms: List[str]
    strength: Optional[str] = None
    manufacturer: Optional[str] = None
    warnings: List[str]
    side_effects: List[str]
    is_verified: bool

    model_config = {"from_attributes": True}


class ScanUploadResponse(BaseModel):
    task_id: str
    message: str = "Scan submitted. Poll /medicine/scan/{task_id} for results."


class ScanResultResponse(BaseModel):
    task_id: str
    status: Literal["pending", "processing", "completed", "failed"]
    medicine_name: Optional[str] = None
    verified: bool = False
    confidence: Optional[float] = None
    expiry_date: Optional[str] = None
    warnings: List[str] = []
    openfda_data: Dict[str, Any] = {}
    error_message: Optional[str] = None


class DoseLogCreate(BaseModel):
    medicine_id: UUID
    reminder_id: Optional[UUID] = None
    scheduled_at: datetime
    taken_at: Optional[datetime] = None
    status: Literal["taken", "missed", "skipped"] = "taken"
    notes: Optional[str] = None


class DoseLogResponse(BaseModel):
    id: UUID
    user_id: UUID
    medicine_id: UUID
    reminder_id: Optional[UUID] = None
    scheduled_at: datetime
    taken_at: Optional[datetime] = None
    status: str
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ReminderCreate(BaseModel):
    medicine_id: UUID
    medicine_name: str
    dose_amount: str = Field(..., min_length=1, max_length=50)
    frequency: Literal["once_daily", "twice_daily", "three_times_daily", "every_x_hours", "as_needed"]
    times_of_day: List[str] = Field(..., min_length=1)
    start_date: datetime
    end_date: Optional[datetime] = None
    notes: Optional[str] = None


class ReminderUpdate(BaseModel):
    dose_amount: Optional[str] = None
    frequency: Optional[str] = None
    times_of_day: Optional[List[str]] = None
    end_date: Optional[datetime] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class ReminderResponse(BaseModel):
    id: UUID
    user_id: UUID
    medicine_id: UUID
    medicine_name: str
    dose_amount: str
    frequency: str
    times_of_day: List[str]
    start_date: datetime
    end_date: Optional[datetime] = None
    is_active: bool
    next_due_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}
