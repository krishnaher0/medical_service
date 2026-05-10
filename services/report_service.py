"""
services/report_service.py
Community health reports: AI moderation, geo-alert broadcast, voting.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from core.exceptions import ConflictError, NotFoundError
from models.report import HealthReport, ReportVote
from schemas.report import HealthReportCreate, HealthReportResponse

logger = logging.getLogger(__name__)


async def create_report(
    reporter_user_id: UUID,
    data: HealthReportCreate,
) -> HealthReportResponse:
    """
    Create a health report.
    Runs AI moderation and broadcasts geo-alerts to nearby users.
    """
    location = {"type": "Point", "coordinates": [data.longitude, data.latitude]}

    report = HealthReport(
        reporter_user_id=reporter_user_id,
        report_type=data.report_type,
        title=data.title,
        description=data.description,
        severity=data.severity,
        location=location,
        address=data.address,
        radius_km=data.radius_km,
    )
    await report.insert()

    # Run AI moderation asynchronously
    try:
        score, approved = await _ai_moderate(data.title, data.description)
        report.ai_moderation_score = score
        report.is_ai_approved = approved
        if approved:
            report.status = "verified"
        await report.save()
    except Exception as exc:
        logger.warning("AI moderation failed for report %s: %s", report.id, exc)

    # Broadcast geo-alert to nearby users
    if report.status == "verified" and data.severity in ("high", "critical"):
        await _broadcast_geo_alert(report)

    return _report_to_response(report)


async def _ai_moderate(title: str, description: str) -> tuple[float, bool]:
    """
    Use OpenAI to moderate report content.
    Returns (harm_score 0.0-1.0, is_approved bool).
    """
    from openai import AsyncOpenAI
    from core.config import settings

    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    prompt = (
        f"Rate the following health report for harmful/false content on a scale 0.0 (safe) to 1.0 (harmful).\n"
        f"Title: {title}\nDescription: {description}\n"
        f"Respond with only a decimal number."
    )
    try:
        response = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=10,
            temperature=0,
        )
        score_str = response.choices[0].message.content.strip()
        score = float(score_str)
        return score, score < 0.5
    except Exception as exc:
        logger.warning("OpenAI moderation error: %s", exc)
        return 0.3, True  # Default: approve with low confidence


async def _broadcast_geo_alert(report: HealthReport) -> None:
    """Send FCM push notifications to users near the report location."""
    from core.database import get_database
    from services.notification_service import send_push_notification
    from models.user import User

    coords = report.location.get("coordinates", [0, 0])
    lng, lat = coords[0], coords[1]

    db = get_database()
    # Find users with health profiles near the report
    pipeline = [
        {
            "$geoNear": {
                "near": {"type": "Point", "coordinates": [lng, lat]},
                "distanceField": "distance_meters",
                "maxDistance": report.radius_km * 1000,
                "spherical": True,
            }
        },
        {"$limit": 100},
    ]

    notified = 0
    async for doc in db["health_profiles"].aggregate(pipeline):
        user_id = doc.get("user_id")
        if user_id and str(user_id) != str(report.reporter_user_id):
            await send_push_notification(
                user_id=user_id,
                title=f"Health Alert: {report.title}",
                body=report.description[:100],
                data={"report_id": str(report.id), "type": "health_alert"},
            )
            notified += 1

    logger.info("Geo-alert sent to %d users for report %s", notified, report.id)


async def list_reports(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    radius_km: float = 10.0,
    report_type: Optional[str] = None,
    severity: Optional[str] = None,
    limit: int = 20,
    skip: int = 0,
) -> List[HealthReportResponse]:
    """List reports, optionally filtered by location and type."""
    if latitude is not None and longitude is not None:
        from core.database import get_database
        db = get_database()
        pipeline = [
            {
                "$geoNear": {
                    "near": {"type": "Point", "coordinates": [longitude, latitude]},
                    "distanceField": "distance_meters",
                    "maxDistance": radius_km * 1000,
                    "spherical": True,
                    "query": {"is_deleted": False, "status": {"$ne": "rejected"}},
                }
            },
            {"$skip": skip},
            {"$limit": limit},
        ]
        reports = []
        async for doc in db["health_reports"].aggregate(pipeline):
            report = await HealthReport.find_one(HealthReport.id == doc["_id"])
            if report:
                reports.append(_report_to_response(report))
        return reports

    query = HealthReport.find(
        HealthReport.is_deleted == False,  # noqa: E712
        HealthReport.status != "rejected",
    )
    if report_type:
        query = query.find(HealthReport.report_type == report_type)
    if severity:
        query = query.find(HealthReport.severity == severity)

    reports = await query.sort(-HealthReport.created_at).skip(skip).limit(limit).to_list()
    return [_report_to_response(r) for r in reports]


async def vote_report(
    report_id: UUID,
    user_id: UUID,
    vote: str,
) -> HealthReportResponse:
    """Upvote or downvote a report. One vote per user."""
    report = await HealthReport.find_one(
        HealthReport.id == report_id,
        HealthReport.is_deleted == False,  # noqa: E712
    )
    if not report:
        raise NotFoundError("Report")

    existing_vote = await ReportVote.find_one(
        ReportVote.report_id == report_id,
        ReportVote.user_id == user_id,
    )
    if existing_vote:
        # Change vote
        if existing_vote.vote == vote:
            raise ConflictError("You have already cast this vote.")
        if existing_vote.vote == "up":
            report.upvotes = max(0, report.upvotes - 1)
            report.downvotes += 1
        else:
            report.downvotes = max(0, report.downvotes - 1)
            report.upvotes += 1
        existing_vote.vote = vote  # type: ignore[assignment]
        await existing_vote.save()
    else:
        vote_doc = ReportVote(report_id=report_id, user_id=user_id, vote=vote)  # type: ignore[arg-type]
        await vote_doc.insert()
        if vote == "up":
            report.upvotes += 1
        else:
            report.downvotes += 1

    await report.save()
    return _report_to_response(report)


async def get_report(report_id: UUID) -> HealthReportResponse:
    report = await HealthReport.find_one(
        HealthReport.id == report_id,
        HealthReport.is_deleted == False,  # noqa: E712
    )
    if not report:
        raise NotFoundError("Report")
    report.view_count += 1
    await report.save()
    return _report_to_response(report)


def _report_to_response(r: HealthReport) -> HealthReportResponse:
    return HealthReportResponse(
        id=r.id,
        reporter_user_id=r.reporter_user_id,
        report_type=r.report_type,
        title=r.title,
        description=r.description,
        severity=r.severity,
        address=r.address,
        radius_km=r.radius_km,
        status=r.status,
        upvotes=r.upvotes,
        downvotes=r.downvotes,
        view_count=r.view_count,
        attachments=r.attachments,
        created_at=r.created_at,
    )
