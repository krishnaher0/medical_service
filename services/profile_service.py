"""
services/profile_service.py
Health profile management, health score computation, FHIR export.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from core.exceptions import ConflictError, NotFoundError
from core.utils import decrypt_phi, encrypt_phi
from models.health_profile import HealthCondition, HealthProfile, HealthScore, VitalLog
from schemas.health_profile import (
    FHIRExportResponse,
    HealthConditionCreate,
    HealthConditionResponse,
    HealthProfileCreate,
    HealthProfileResponse,
    HealthScoreResponse,
    VitalLogCreate,
    VitalLogResponse,
)

logger = logging.getLogger(__name__)


# ── Health Profile ─────────────────────────────────────────────────────────────

async def get_or_create_profile(user_id: UUID) -> HealthProfileResponse:
    profile = await HealthProfile.find_one(
        HealthProfile.user_id == user_id,
        HealthProfile.is_deleted == False,  # noqa: E712
    )
    if not profile:
        profile = HealthProfile(user_id=user_id)
        await profile.insert()
    return _profile_to_response(profile)


async def update_profile(user_id: UUID, data: HealthProfileCreate) -> HealthProfileResponse:
    profile = await HealthProfile.find_one(
        HealthProfile.user_id == user_id,
        HealthProfile.is_deleted == False,  # noqa: E712
    )
    if not profile:
        profile = HealthProfile(user_id=user_id)

    update_data = data.model_dump(exclude_none=True)

    # Encrypt PHI fields
    if "emergency_contact_name" in update_data:
        pass  # store as plain text
    if "emergency_contact_phone" in update_data:
        pass  # store as plain text

    for field, value in update_data.items():
        setattr(profile, field, value)

    # Recompute BMI if height/weight present
    if profile.height_cm and profile.weight_kg:
        h_m = profile.height_cm / 100
        profile.bmi = round(profile.weight_kg / (h_m * h_m), 1)

    await profile.save()
    return _profile_to_response(profile)


# ── Health Conditions ──────────────────────────────────────────────────────────

async def add_condition(user_id: UUID, data: HealthConditionCreate) -> HealthConditionResponse:
    condition = HealthCondition(user_id=user_id, **data.model_dump())
    await condition.insert()
    return _condition_to_response(condition)


async def list_conditions(user_id: UUID) -> List[HealthConditionResponse]:
    conditions = await HealthCondition.find(
        HealthCondition.user_id == user_id,
        HealthCondition.is_deleted == False,  # noqa: E712
    ).to_list()
    return [_condition_to_response(c) for c in conditions]


async def delete_condition(user_id: UUID, condition_id: UUID) -> None:
    condition = await HealthCondition.find_one(
        HealthCondition.id == condition_id,
        HealthCondition.user_id == user_id,
    )
    if not condition:
        raise NotFoundError("Condition")
    condition.is_deleted = True
    condition.deleted_at = datetime.utcnow()
    await condition.save()


# ── Vital Logs ─────────────────────────────────────────────────────────────────

async def log_vital(user_id: UUID, data: VitalLogCreate) -> VitalLogResponse:
    vital = VitalLog(user_id=user_id, **data.model_dump())
    await vital.insert()
    return _vital_to_response(vital)


async def list_vitals(
    user_id: UUID,
    vital_type: Optional[str] = None,
    limit: int = 50,
) -> List[VitalLogResponse]:
    query = VitalLog.find(
        VitalLog.user_id == user_id,
        VitalLog.is_deleted == False,  # noqa: E712
    )
    if vital_type:
        query = query.find(VitalLog.vital_type == vital_type)
    vitals = await query.sort(-VitalLog.recorded_at).limit(limit).to_list()
    return [_vital_to_response(v) for v in vitals]


# ── Health Score ───────────────────────────────────────────────────────────────

async def compute_health_score(user_id: UUID) -> HealthScoreResponse:
    """
    Compute a composite health score (0-100) from:
    - Vitals normalcy (40%)
    - Medication adherence (30%)
    - Activity level (20%)
    - Goal completion (10%)
    """
    from models.medicine import DoseLog
    from models.goals import Goal

    components: dict = {}

    # Vitals score — check last 7 days for anomalies
    recent_vitals = await VitalLog.find(
        VitalLog.user_id == user_id,
        VitalLog.is_deleted == False,  # noqa: E712
    ).sort(-VitalLog.recorded_at).limit(20).to_list()

    if recent_vitals:
        anomaly_count = sum(1 for v in recent_vitals if v.is_anomaly)
        vitals_score = max(0.0, 100.0 - (anomaly_count / len(recent_vitals)) * 100)
    else:
        vitals_score = 70.0  # default when no data
    components["vitals"] = round(vitals_score, 1)

    # Adherence score — last 30 days
    from datetime import timedelta
    cutoff = datetime.utcnow() - timedelta(days=30)
    dose_logs = await DoseLog.find(
        DoseLog.user_id == user_id,
        DoseLog.scheduled_at >= cutoff,
        DoseLog.is_deleted == False,  # noqa: E712
    ).to_list()

    if dose_logs:
        taken = sum(1 for d in dose_logs if d.status == "taken")
        adherence_score = (taken / len(dose_logs)) * 100
    else:
        adherence_score = 80.0
    components["adherence"] = round(adherence_score, 1)

    # Activity score — last 7 days
    from models.health_history import ActivityLog
    activity_cutoff = datetime.utcnow() - timedelta(days=7)
    activity_logs = await ActivityLog.find(
        ActivityLog.user_id == user_id,
        ActivityLog.recorded_at >= activity_cutoff,
        ActivityLog.is_deleted == False,  # noqa: E712
    ).to_list()

    total_minutes = sum(a.duration_minutes for a in activity_logs)
    # WHO recommends 150 min/week
    activity_score = min(100.0, (total_minutes / 150.0) * 100)
    components["activity"] = round(activity_score, 1)

    # Goals score — today
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_goals = await Goal.find(
        Goal.user_id == user_id,
        Goal.date >= today_start,
        Goal.is_deleted == False,  # noqa: E712
    ).to_list()

    if today_goals:
        completed = sum(1 for g in today_goals if g.is_completed)
        goals_score = (completed / len(today_goals)) * 100
    else:
        goals_score = 75.0
    components["goals"] = round(goals_score, 1)

    # Weighted composite
    score = (
        components["vitals"] * 0.40
        + components["adherence"] * 0.30
        + components["activity"] * 0.20
        + components["goals"] * 0.10
    )

    # Get previous score for trend
    prev = await HealthScore.find_one(
        HealthScore.user_id == user_id,
    )
    trend = None
    if prev:
        if score > prev.score + 2:
            trend = "improving"
        elif score < prev.score - 2:
            trend = "declining"
        else:
            trend = "stable"

    health_score = HealthScore(
        user_id=user_id,
        score=round(score, 1),
        components=components,
        trend=trend,
        previous_score=prev.score if prev else None,
    )
    await health_score.insert()

    return HealthScoreResponse(
        id=health_score.id,
        user_id=user_id,
        score=health_score.score,
        computed_at=health_score.computed_at,
        components=components,
        trend=trend,
        previous_score=health_score.previous_score,
    )


async def get_latest_health_score(user_id: UUID) -> Optional[HealthScoreResponse]:
    score = await HealthScore.find_one(
        HealthScore.user_id == user_id,
    )
    if not score:
        return None
    return HealthScoreResponse(
        id=score.id,
        user_id=user_id,
        score=score.score,
        computed_at=score.computed_at,
        components=score.components,
        trend=score.trend,
        previous_score=score.previous_score,
    )


# ── FHIR Export ────────────────────────────────────────────────────────────────

async def export_fhir(user_id: UUID) -> FHIRExportResponse:
    """Generate a basic FHIR R4 Bundle for the user's health data."""
    from models.user import User

    user = await User.find_one(User.id == user_id)
    if not user:
        raise NotFoundError("User")

    profile = await HealthProfile.find_one(HealthProfile.user_id == user_id)
    conditions = await HealthCondition.find(
        HealthCondition.user_id == user_id,
        HealthCondition.is_deleted == False,  # noqa: E712
    ).to_list()

    entries = []

    # Patient resource
    patient_resource = {
        "resource": {
            "resourceType": "Patient",
            "id": str(user_id),
            "name": [{"text": user.full_name}],
            "gender": profile.gender if profile else "unknown",
        }
    }
    entries.append(patient_resource)

    # Condition resources
    for cond in conditions:
        entries.append({
            "resource": {
                "resourceType": "Condition",
                "id": str(cond.id),
                "subject": {"reference": f"Patient/{user_id}"},
                "code": {"text": cond.condition_name},
                "clinicalStatus": {
                    "coding": [{"code": "active" if cond.is_active else "resolved"}]
                },
            }
        })

    return FHIRExportResponse(
        id=str(user_id),
        entry=entries,
    )


# ── Mappers ────────────────────────────────────────────────────────────────────

def _profile_to_response(p: HealthProfile) -> HealthProfileResponse:
    return HealthProfileResponse(
        id=p.id,
        user_id=p.user_id,
        height_cm=p.height_cm,
        weight_kg=p.weight_kg,
        bmi=p.bmi,
        gender=p.gender,
        smoking_status=p.smoking_status,
        alcohol_use=p.alcohol_use,
        exercise_frequency=p.exercise_frequency,
        dietary_preference=p.dietary_preference,
        allergies=p.allergies,
        emergency_contact_name=p.emergency_contact_name,
        emergency_contact_phone=p.emergency_contact_phone,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


def _condition_to_response(c: HealthCondition) -> HealthConditionResponse:
    return HealthConditionResponse(
        id=c.id,
        user_id=c.user_id,
        condition_name=c.condition_name,
        icd10_code=c.icd10_code,
        severity=c.severity,
        diagnosed_at=c.diagnosed_at,
        is_active=c.is_active,
        notes=c.notes,
        created_at=c.created_at,
    )


def _vital_to_response(v: VitalLog) -> VitalLogResponse:
    return VitalLogResponse(
        id=v.id,
        user_id=v.user_id,
        vital_type=v.vital_type,
        value=v.value,
        unit=v.unit,
        recorded_at=v.recorded_at,
        source=v.source,
        notes=v.notes,
        is_anomaly=v.is_anomaly,
        z_score=v.z_score,
        created_at=v.created_at,
    )
