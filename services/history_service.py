"""
services/history_service.py
Health history: disease episodes, activity logs, donations, unified timeline.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID

from core.exceptions import NotFoundError
from models.health_history import ActivityLog, DiseaseEpisode, DonationRecord, HealthInsight
from schemas.health_history import (
    ActivityLogCreate,
    ActivityLogResponse,
    DiseaseEpisodeCreate,
    DiseaseEpisodeResponse,
    DonationRecordCreate,
    DonationRecordResponse,
    HealthInsightResponse,
    TimelineEntry,
)

logger = logging.getLogger(__name__)


# ── Disease Episodes ───────────────────────────────────────────────────────────

async def create_episode(user_id: UUID, data: DiseaseEpisodeCreate) -> DiseaseEpisodeResponse:
    episode = DiseaseEpisode(user_id=user_id, **data.model_dump())
    await episode.insert()
    logger.info("Disease episode created for user %s: %s", user_id, data.disease_name)
    return _episode_to_response(episode)


async def list_episodes(
    user_id: UUID,
    limit: int = 50,
    skip: int = 0,
) -> List[DiseaseEpisodeResponse]:
    episodes = await DiseaseEpisode.find(
        DiseaseEpisode.user_id == user_id,
        DiseaseEpisode.is_deleted == False,  # noqa: E712
    ).sort(-DiseaseEpisode.onset_date).skip(skip).limit(limit).to_list()
    return [_episode_to_response(e) for e in episodes]


async def get_episode(user_id: UUID, episode_id: UUID) -> DiseaseEpisodeResponse:
    episode = await DiseaseEpisode.find_one(
        DiseaseEpisode.id == episode_id,
        DiseaseEpisode.user_id == user_id,
        DiseaseEpisode.is_deleted == False,  # noqa: E712
    )
    if not episode:
        raise NotFoundError("Disease episode")
    return _episode_to_response(episode)


async def delete_episode(user_id: UUID, episode_id: UUID) -> None:
    episode = await DiseaseEpisode.find_one(
        DiseaseEpisode.id == episode_id,
        DiseaseEpisode.user_id == user_id,
    )
    if not episode:
        raise NotFoundError("Disease episode")
    episode.is_deleted = True
    episode.deleted_at = datetime.utcnow()
    await episode.save()


# ── Activity Logs ──────────────────────────────────────────────────────────────

async def log_activity(user_id: UUID, data: ActivityLogCreate) -> ActivityLogResponse:
    activity = ActivityLog(user_id=user_id, **data.model_dump())
    await activity.insert()
    return _activity_to_response(activity)


async def list_activities(
    user_id: UUID,
    limit: int = 50,
    skip: int = 0,
) -> List[ActivityLogResponse]:
    activities = await ActivityLog.find(
        ActivityLog.user_id == user_id,
        ActivityLog.is_deleted == False,  # noqa: E712
    ).sort(-ActivityLog.recorded_at).skip(skip).limit(limit).to_list()
    return [_activity_to_response(a) for a in activities]


# ── Donation Records ───────────────────────────────────────────────────────────

async def add_donation(user_id: UUID, data: DonationRecordCreate) -> DonationRecordResponse:
    donation = DonationRecord(user_id=user_id, **data.model_dump())
    await donation.insert()

    # Update donor profile eligibility
    await _update_donor_eligibility(user_id, data.donated_at)

    return _donation_to_response(donation)


async def list_donations(user_id: UUID) -> List[DonationRecordResponse]:
    donations = await DonationRecord.find(
        DonationRecord.user_id == user_id,
        DonationRecord.is_deleted == False,  # noqa: E712
    ).sort(-DonationRecord.donated_at).to_list()
    return [_donation_to_response(d) for d in donations]


async def _update_donor_eligibility(user_id: UUID, donated_at: datetime) -> None:
    """Mark donor ineligible for 56 days after donation."""
    from models.blood_bank import DonorProfile

    donor = await DonorProfile.find_one(DonorProfile.user_id == user_id)
    if donor:
        donor.last_donation_date = donated_at
        donor.total_donations += 1
        donor.is_eligible = (datetime.utcnow() - donated_at).days >= 56
        await donor.save()


# ── Health Insights ────────────────────────────────────────────────────────────

async def list_insights(
    user_id: UUID,
    limit: int = 10,
) -> List[HealthInsightResponse]:
    insights = await HealthInsight.find(
        HealthInsight.user_id == user_id,
        HealthInsight.is_deleted == False,  # noqa: E712
    ).sort(-HealthInsight.created_at).limit(limit).to_list()
    return [_insight_to_response(i) for i in insights]


async def mark_insight_read(user_id: UUID, insight_id: UUID) -> None:
    insight = await HealthInsight.find_one(
        HealthInsight.id == insight_id,
        HealthInsight.user_id == user_id,
    )
    if not insight:
        raise NotFoundError("Insight")
    insight.is_read = True
    await insight.save()


# ── Unified Timeline ───────────────────────────────────────────────────────────

async def get_timeline(
    user_id: UUID,
    limit: int = 30,
    skip: int = 0,
) -> List[TimelineEntry]:
    """
    Build a unified chronological timeline of health events.
    Merges disease episodes, activities, donations, and insights.
    """
    entries: List[TimelineEntry] = []

    # Disease episodes
    episodes = await DiseaseEpisode.find(
        DiseaseEpisode.user_id == user_id,
        DiseaseEpisode.is_deleted == False,  # noqa: E712
    ).sort(-DiseaseEpisode.onset_date).limit(limit).to_list()

    for ep in episodes:
        entries.append(TimelineEntry(
            entry_type="disease_episode",
            entry_id=ep.id,
            title=ep.disease_name,
            description=f"Severity: {ep.severity or 'unknown'}",
            occurred_at=ep.onset_date,
            metadata={"symptoms": ep.symptoms, "hospitalized": ep.hospitalized},
        ))

    # Activities
    activities = await ActivityLog.find(
        ActivityLog.user_id == user_id,
        ActivityLog.is_deleted == False,  # noqa: E712
    ).sort(-ActivityLog.recorded_at).limit(limit).to_list()

    for act in activities:
        entries.append(TimelineEntry(
            entry_type="activity",
            entry_id=act.id,
            title=act.activity_type.replace("_", " ").title(),
            description=f"{act.duration_minutes:.0f} min",
            occurred_at=act.recorded_at,
            metadata={"calories": act.calories_burned, "steps": act.steps},
        ))

    # Donations
    donations = await DonationRecord.find(
        DonationRecord.user_id == user_id,
        DonationRecord.is_deleted == False,  # noqa: E712
    ).sort(-DonationRecord.donated_at).limit(limit).to_list()

    for don in donations:
        entries.append(TimelineEntry(
            entry_type="donation",
            entry_id=don.id,
            title=f"{don.donation_type.replace('_', ' ').title()} Donation",
            occurred_at=don.donated_at,
            metadata={"volume_ml": don.volume_ml},
        ))

    # Sort all entries by occurred_at descending
    entries.sort(key=lambda e: e.occurred_at, reverse=True)
    return entries[skip: skip + limit]


# ── Mappers ────────────────────────────────────────────────────────────────────

def _episode_to_response(e: DiseaseEpisode) -> DiseaseEpisodeResponse:
    return DiseaseEpisodeResponse(
        id=e.id, user_id=e.user_id, disease_name=e.disease_name,
        icd10_code=e.icd10_code, symptoms=e.symptoms, onset_date=e.onset_date,
        recovery_date=e.recovery_date, severity=e.severity,
        treatment_notes=e.treatment_notes, hospitalized=e.hospitalized,
        created_at=e.created_at,
    )


def _activity_to_response(a: ActivityLog) -> ActivityLogResponse:
    return ActivityLogResponse(
        id=a.id, user_id=a.user_id, activity_type=a.activity_type,
        duration_minutes=a.duration_minutes, calories_burned=a.calories_burned,
        distance_km=a.distance_km, steps=a.steps, heart_rate_avg=a.heart_rate_avg,
        recorded_at=a.recorded_at, created_at=a.created_at,
    )


def _donation_to_response(d: DonationRecord) -> DonationRecordResponse:
    return DonationRecordResponse(
        id=d.id, user_id=d.user_id, donation_type=d.donation_type,
        donated_at=d.donated_at, blood_bank_id=d.blood_bank_id,
        volume_ml=d.volume_ml, notes=d.notes, created_at=d.created_at,
    )


def _insight_to_response(i: HealthInsight) -> HealthInsightResponse:
    return HealthInsightResponse(
        id=i.id, user_id=i.user_id, insight_type=i.insight_type,
        title=i.title, body=i.body, confidence=i.confidence,
        supporting_data=i.supporting_data, is_read=i.is_read,
        created_at=i.created_at,
    )
