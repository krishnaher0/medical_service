"""
services/pattern_service.py
Seasonal risk analysis, adherence-relapse correlation, vital z-score anomaly detection.
"""
from __future__ import annotations

import logging
import math
import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from models.health_history import DiseaseEpisode, HealthInsight
from models.health_profile import VitalLog
from models.medicine import DoseLog

logger = logging.getLogger(__name__)


# ── Seasonal Risk Analysis ─────────────────────────────────────────────────────

async def compute_seasonal_risk(user_id: UUID) -> Dict[str, Any]:
    """
    Group disease episodes by month. Flag months with 2+ occurrences as high-risk.
    Returns: {month_name: count, high_risk_months: [...]}
    """
    episodes = await DiseaseEpisode.find(
        DiseaseEpisode.user_id == user_id,
        DiseaseEpisode.is_deleted == False,  # noqa: E712
    ).to_list()

    month_counts: Dict[int, int] = defaultdict(int)
    for ep in episodes:
        month_counts[ep.onset_date.month] += 1

    month_names = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ]

    high_risk_months = [
        month_names[m - 1] for m, count in month_counts.items() if count >= 2
    ]

    return {
        "monthly_counts": {month_names[m - 1]: c for m, c in month_counts.items()},
        "high_risk_months": high_risk_months,
        "total_episodes": len(episodes),
    }


# ── Adherence-Relapse Correlation ──────────────────────────────────────────────

async def compute_adherence_relapse(user_id: UUID) -> Dict[str, Any]:
    """
    For each medicine, check if missed doses preceded a disease episode within 14 days.
    Returns correlation data per medicine.
    """
    episodes = await DiseaseEpisode.find(
        DiseaseEpisode.user_id == user_id,
        DiseaseEpisode.is_deleted == False,  # noqa: E712
    ).to_list()

    dose_logs = await DoseLog.find(
        DoseLog.user_id == user_id,
        DoseLog.status == "missed",
        DoseLog.is_deleted == False,  # noqa: E712
    ).to_list()

    correlations: Dict[str, Dict[str, Any]] = {}

    # Group missed doses by medicine
    missed_by_medicine: Dict[str, List[datetime]] = defaultdict(list)
    for dose in dose_logs:
        missed_by_medicine[str(dose.medicine_id)].append(dose.scheduled_at)

    for medicine_id, missed_dates in missed_by_medicine.items():
        relapse_count = 0
        for missed_date in missed_dates:
            window_end = missed_date + timedelta(days=14)
            for episode in episodes:
                if missed_date <= episode.onset_date <= window_end:
                    relapse_count += 1
                    break

        total_missed = len(missed_dates)
        correlation_rate = relapse_count / total_missed if total_missed > 0 else 0.0

        correlations[medicine_id] = {
            "total_missed_doses": total_missed,
            "relapses_within_14_days": relapse_count,
            "correlation_rate": round(correlation_rate, 3),
            "high_risk": correlation_rate > 0.3,
        }

    return {"medicine_correlations": correlations}


# ── Vital Z-Score Anomaly Detection ───────────────────────────────────────────

async def compute_vital_anomalies(user_id: UUID) -> Dict[str, Any]:
    """
    Compute personal z-score for each vital type.
    Flag readings where |z| > 2.0 as anomalies.
    Updates VitalLog.is_anomaly and VitalLog.z_score fields.
    """
    vital_types = [
        "blood_pressure_systolic", "blood_pressure_diastolic",
        "heart_rate", "blood_glucose", "oxygen_saturation",
        "temperature", "weight",
    ]

    anomalies: Dict[str, List[Dict]] = {}

    for vital_type in vital_types:
        vitals = await VitalLog.find(
            VitalLog.user_id == user_id,
            VitalLog.vital_type == vital_type,
            VitalLog.is_deleted == False,  # noqa: E712
        ).sort(VitalLog.recorded_at).to_list()

        if len(vitals) < 3:
            continue  # Need at least 3 data points for meaningful stats

        values = [v.value for v in vitals]
        mean = statistics.mean(values)
        try:
            std = statistics.stdev(values)
        except statistics.StatisticsError:
            continue

        if std == 0:
            continue

        type_anomalies = []
        for vital in vitals:
            z = (vital.value - mean) / std
            is_anomaly = abs(z) > 2.0

            if vital.is_anomaly != is_anomaly or vital.z_score != round(z, 3):
                vital.is_anomaly = is_anomaly
                vital.z_score = round(z, 3)
                await vital.save()

            if is_anomaly:
                type_anomalies.append({
                    "vital_id": str(vital.id),
                    "value": vital.value,
                    "z_score": round(z, 3),
                    "recorded_at": vital.recorded_at.isoformat(),
                })

        if type_anomalies:
            anomalies[vital_type] = type_anomalies

    return {
        "anomalies_by_type": anomalies,
        "total_anomalies": sum(len(v) for v in anomalies.values()),
    }


# ── Top Insights ───────────────────────────────────────────────────────────────

async def get_top_insights(user_id: UUID, limit: int = 3) -> List[Dict[str, Any]]:
    """Return the top N health insights for a user (for goal suggestions)."""
    insights = await HealthInsight.find(
        HealthInsight.user_id == user_id,
        HealthInsight.is_deleted == False,  # noqa: E712
    ).sort(-HealthInsight.confidence).limit(limit).to_list()

    return [
        {
            "type": i.insight_type,
            "title": i.title,
            "body": i.body,
            "confidence": i.confidence,
        }
        for i in insights
    ]


# ── Full Aggregation ───────────────────────────────────────────────────────────

async def aggregate_user_health(user_id: UUID) -> Dict[str, Any]:
    """
    Run all pattern analyses for a user and generate AI insights.
    Called by the nightly Celery task.
    """
    seasonal = await compute_seasonal_risk(user_id)
    adherence = await compute_adherence_relapse(user_id)
    anomalies = await compute_vital_anomalies(user_id)

    patterns = {
        "seasonal_risk": seasonal,
        "adherence_relapse": adherence,
        "vital_anomaly": anomalies,
    }

    # Generate AI insights for significant patterns
    insights_created = []

    if seasonal.get("high_risk_months"):
        insight = await _generate_insight(
            user_id=user_id,
            insight_type="seasonal_risk",
            pattern_data=seasonal,
            prompt=f"The user has recurring illness in these months: {', '.join(seasonal['high_risk_months'])}. "
                   f"Write a brief, actionable health insight (2-3 sentences) about seasonal health risks.",
        )
        if insight:
            insights_created.append(insight)

    for med_id, corr in adherence.get("medicine_correlations", {}).items():
        if corr.get("high_risk"):
            insight = await _generate_insight(
                user_id=user_id,
                insight_type="adherence_relapse",
                pattern_data=corr,
                prompt=f"The user missed medication and had {corr['relapses_within_14_days']} relapses within 14 days "
                       f"(correlation rate: {corr['correlation_rate']:.0%}). Write a brief adherence reminder insight.",
            )
            if insight:
                insights_created.append(insight)

    if anomalies.get("total_anomalies", 0) > 0:
        insight = await _generate_insight(
            user_id=user_id,
            insight_type="vital_anomaly",
            pattern_data=anomalies,
            prompt=f"The user has {anomalies['total_anomalies']} vital sign anomalies detected. "
                   f"Affected types: {', '.join(anomalies['anomalies_by_type'].keys())}. "
                   f"Write a brief, non-alarming health monitoring insight.",
        )
        if insight:
            insights_created.append(insight)

    return {"patterns": patterns, "insights_created": len(insights_created)}


async def _generate_insight(
    user_id: UUID,
    insight_type: str,
    pattern_data: Dict[str, Any],
    prompt: str,
) -> Optional[HealthInsight]:
    """Call OpenAI to generate a human-readable insight and store it."""
    from openai import AsyncOpenAI
    from core.config import settings

    try:
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        response = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "You are a helpful health advisor. Be concise and supportive."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=200,
            temperature=0.7,
        )
        body = response.choices[0].message.content.strip()

        # Estimate confidence from pattern strength
        confidence = min(0.95, 0.5 + len(str(pattern_data)) / 1000)

        insight = HealthInsight(
            user_id=user_id,
            insight_type=insight_type,  # type: ignore[arg-type]
            title=_insight_title(insight_type),
            body=body,
            confidence=round(confidence, 2),
            supporting_data=pattern_data,
        )
        await insight.insert()
        return insight

    except Exception as exc:
        logger.error("Failed to generate insight for user %s: %s", user_id, exc)
        return None


def _insight_title(insight_type: str) -> str:
    titles = {
        "seasonal_risk": "Seasonal Health Pattern Detected",
        "adherence_relapse": "Medication Adherence Alert",
        "vital_anomaly": "Vital Sign Anomaly Detected",
        "general": "Health Insight",
    }
    return titles.get(insight_type, "Health Insight")
