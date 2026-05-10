"""
api/v1/medicine.py
Medicine catalogue, OCR scan upload/poll, dose logs, reminders.
"""
from __future__ import annotations

import json
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile

from core.dependencies import get_current_user
from core.exceptions import BadRequestError, NotFoundError
from core.redis import get_redis
from core.utils import (
    MAX_UPLOAD_SIZE_BYTES,
    ALLOWED_IMAGE_MIME_TYPES,
    build_s3_key,
    upload_to_s3,
    validate_upload_mime,
)
from models.medicine import Medicine, MedicineScan, DoseLog, Reminder
from schemas.medicine import (
    DoseLogCreate,
    DoseLogResponse,
    MedicineResponse,
    ReminderCreate,
    ReminderResponse,
    ReminderUpdate,
    ScanResultResponse,
    ScanUploadResponse,
)
from services import history_service

router = APIRouter(prefix="/medicine", tags=["Medicine"])


# ── Medicine Catalogue ─────────────────────────────────────────────────────────

@router.get("/search", response_model=List[MedicineResponse])
async def search_medicines(
    q: str = Query(..., min_length=2),
    limit: int = Query(default=10, ge=1, le=50),
    current_user=Depends(get_current_user),
) -> List[MedicineResponse]:
    """Full-text search the medicine catalogue."""
    medicines = await Medicine.find(
        {"$text": {"$search": q}},
        Medicine.is_deleted == False,  # noqa: E712
    ).limit(limit).to_list()
    return [_medicine_to_response(m) for m in medicines]


@router.get("/{medicine_id}", response_model=MedicineResponse)
async def get_medicine(
    medicine_id: str,
    current_user=Depends(get_current_user),
) -> MedicineResponse:
    """Get a medicine by ID."""
    from uuid import UUID
    med = await Medicine.find_one(Medicine.id == UUID(medicine_id))
    if not med:
        raise NotFoundError("Medicine")
    return _medicine_to_response(med)


# ── OCR Scan ───────────────────────────────────────────────────────────────────

@router.post("/scan", response_model=ScanUploadResponse, status_code=202)
async def upload_scan(
    file: UploadFile = File(...),
    current_user=Depends(get_current_user),
) -> ScanUploadResponse:
    """
    Upload a medicine image for OCR scanning.
    Returns a task_id to poll for results.
    """
    content = await file.read()

    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise BadRequestError("File exceeds 10 MB limit.")

    try:
        mime_type = validate_upload_mime(
            content,
            file.filename or "upload",
            allowed_types=ALLOWED_IMAGE_MIME_TYPES,
        )
    except ValueError as exc:
        raise BadRequestError(str(exc))

    # Upload to S3
    s3_key = build_s3_key("medicine_scans", current_user.id, file.filename or "scan.jpg")
    await upload_to_s3(content, s3_key, mime_type)

    # Create scan record
    task_id = str(uuid.uuid4())
    scan = MedicineScan(
        user_id=current_user.id,
        task_id=task_id,
        s3_key=s3_key,
        status="pending",
    )
    await scan.insert()

    # Enqueue Celery task
    from workers.tasks.ocr_tasks import process_medicine_scan
    process_medicine_scan.apply_async(
        args=[task_id, s3_key, str(current_user.id)],
        queue="ocr",
    )

    return ScanUploadResponse(task_id=task_id)


@router.get("/scan/{task_id}", response_model=ScanResultResponse)
async def get_scan_result(
    task_id: str,
    redis=Depends(get_redis),
    current_user=Depends(get_current_user),
) -> ScanResultResponse:
    """Poll for OCR scan result (stored in Redis for 1 hour)."""
    result_key = f"scan_result:{task_id}"
    cached = await redis.get(result_key)

    if cached:
        data = json.loads(cached)
        return ScanResultResponse(**data)

    # Fall back to DB
    scan = await MedicineScan.find_one(
        MedicineScan.task_id == task_id,
        MedicineScan.user_id == current_user.id,
    )
    if not scan:
        raise NotFoundError("Scan")

    return ScanResultResponse(
        task_id=task_id,
        status=scan.status,
        medicine_name=scan.medicine_name,
        verified=scan.verified,
        confidence=scan.confidence,
        expiry_date=scan.expiry_date,
        warnings=scan.warnings,
        openfda_data=scan.openfda_data,
        error_message=scan.error_message,
    )


# ── Dose Logs ──────────────────────────────────────────────────────────────────

@router.post("/doses", response_model=DoseLogResponse, status_code=201)
async def log_dose(
    body: DoseLogCreate,
    current_user=Depends(get_current_user),
) -> DoseLogResponse:
    """Log a medicine dose (taken / missed / skipped)."""
    dose = DoseLog(user_id=current_user.id, **body.model_dump())
    await dose.insert()
    return _dose_to_response(dose)


@router.get("/doses", response_model=List[DoseLogResponse])
async def list_doses(
    medicine_id: Optional[str] = Query(None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user=Depends(get_current_user),
) -> List[DoseLogResponse]:
    """List dose logs."""
    from uuid import UUID
    query = DoseLog.find(
        DoseLog.user_id == current_user.id,
        DoseLog.is_deleted == False,  # noqa: E712
    )
    if medicine_id:
        query = query.find(DoseLog.medicine_id == UUID(medicine_id))
    doses = await query.sort(-DoseLog.scheduled_at).limit(limit).to_list()
    return [_dose_to_response(d) for d in doses]


# ── Reminders ──────────────────────────────────────────────────────────────────

@router.post("/reminders", response_model=ReminderResponse, status_code=201)
async def create_reminder(
    body: ReminderCreate,
    current_user=Depends(get_current_user),
) -> ReminderResponse:
    """Create a medicine reminder."""
    reminder = Reminder(user_id=current_user.id, **body.model_dump())
    # Set next_due_at to start_date initially
    reminder.next_due_at = body.start_date
    await reminder.insert()
    return _reminder_to_response(reminder)


@router.get("/reminders", response_model=List[ReminderResponse])
async def list_reminders(
    active_only: bool = Query(default=True),
    current_user=Depends(get_current_user),
) -> List[ReminderResponse]:
    """List medicine reminders."""
    query = Reminder.find(
        Reminder.user_id == current_user.id,
        Reminder.is_deleted == False,  # noqa: E712
    )
    if active_only:
        query = query.find(Reminder.is_active == True)  # noqa: E712
    reminders = await query.to_list()
    return [_reminder_to_response(r) for r in reminders]


@router.patch("/reminders/{reminder_id}", response_model=ReminderResponse)
async def update_reminder(
    reminder_id: str,
    body: ReminderUpdate,
    current_user=Depends(get_current_user),
) -> ReminderResponse:
    """Update a reminder."""
    from uuid import UUID
    reminder = await Reminder.find_one(
        Reminder.id == UUID(reminder_id),
        Reminder.user_id == current_user.id,
    )
    if not reminder:
        raise NotFoundError("Reminder")
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(reminder, field, value)
    await reminder.save()
    return _reminder_to_response(reminder)


@router.delete("/reminders/{reminder_id}", status_code=200)
async def delete_reminder(
    reminder_id: str,
    current_user=Depends(get_current_user),
) -> dict:
    """Soft-delete a reminder."""
    from uuid import UUID
    from datetime import datetime
    reminder = await Reminder.find_one(
        Reminder.id == UUID(reminder_id),
        Reminder.user_id == current_user.id,
    )
    if not reminder:
        raise NotFoundError("Reminder")
    reminder.is_deleted = True
    reminder.deleted_at = datetime.utcnow()
    await reminder.save()
    return {"message": "Reminder deleted successfully"}


# ── Mappers ────────────────────────────────────────────────────────────────────

def _medicine_to_response(m: Medicine) -> MedicineResponse:
    return MedicineResponse(
        id=m.id, name=m.name, generic_name=m.generic_name,
        brand_names=m.brand_names, drug_class=m.drug_class,
        dosage_forms=m.dosage_forms, strength=m.strength,
        manufacturer=m.manufacturer, warnings=m.warnings,
        side_effects=m.side_effects, is_verified=m.is_verified,
    )


def _dose_to_response(d: DoseLog) -> DoseLogResponse:
    return DoseLogResponse(
        id=d.id, user_id=d.user_id, medicine_id=d.medicine_id,
        reminder_id=d.reminder_id, scheduled_at=d.scheduled_at,
        taken_at=d.taken_at, status=d.status, notes=d.notes,
        created_at=d.created_at,
    )


def _reminder_to_response(r: Reminder) -> ReminderResponse:
    return ReminderResponse(
        id=r.id, user_id=r.user_id, medicine_id=r.medicine_id,
        medicine_name=r.medicine_name, dose_amount=r.dose_amount,
        frequency=r.frequency, times_of_day=r.times_of_day,
        start_date=r.start_date, end_date=r.end_date,
        is_active=r.is_active, next_due_at=r.next_due_at,
        notes=r.notes, created_at=r.created_at,
    )
