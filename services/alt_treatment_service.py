"""
services/alt_treatment_service.py
Alternative treatment lookup: symptom NLP extraction, treatment ranking.
"""
from __future__ import annotations

import logging
import re
from typing import List, Optional
from uuid import UUID

from rapidfuzz import fuzz, process

from core.exceptions import NotFoundError
from models.alt_treatment import AltTreatment, SymptomTreatmentMap
from schemas.alt_treatment import (
    AltTreatmentResponse,
    SymptomSearchRequest,
    TreatmentSuggestionResponse,
)

logger = logging.getLogger(__name__)

# Common symptom keywords for NLP extraction
SYMPTOM_KEYWORDS = [
    "headache", "fever", "cough", "cold", "nausea", "vomiting", "diarrhea",
    "fatigue", "insomnia", "anxiety", "stress", "depression", "pain", "inflammation",
    "allergy", "asthma", "diabetes", "hypertension", "arthritis", "back pain",
    "joint pain", "muscle pain", "stomach ache", "indigestion", "constipation",
    "skin rash", "eczema", "acne", "hair loss", "weight gain", "weight loss",
]


def extract_symptoms_from_text(text: str) -> List[str]:
    """
    Extract symptom keywords from free-form text using fuzzy matching.
    Returns list of normalised symptom strings.
    """
    text_lower = text.lower()
    found_symptoms = []

    for keyword in SYMPTOM_KEYWORDS:
        # Direct substring match
        if keyword in text_lower:
            found_symptoms.append(keyword)
            continue

        # Fuzzy match for typos
        words = re.findall(r"\b\w+\b", text_lower)
        for word in words:
            if len(word) > 4 and fuzz.ratio(word, keyword) > 85:
                found_symptoms.append(keyword)
                break

    return list(set(found_symptoms))


async def search_treatments_by_symptoms(
    request: SymptomSearchRequest,
) -> List[TreatmentSuggestionResponse]:
    """
    Find alternative treatments for given symptoms.
    Uses SymptomTreatmentMap for direct lookups, falls back to text search.
    """
    all_treatment_ids: dict[UUID, float] = {}
    matched_symptoms_map: dict[UUID, List[str]] = {}

    for symptom in request.symptoms:
        # Normalise symptom
        normalised = symptom.lower().strip()

        # Direct map lookup
        mapping = await SymptomTreatmentMap.find_one(
            SymptomTreatmentMap.symptom == normalised
        )

        if mapping:
            for tid, score in zip(mapping.treatment_ids, mapping.relevance_scores):
                if tid not in all_treatment_ids or all_treatment_ids[tid] < score:
                    all_treatment_ids[tid] = score
                matched_symptoms_map.setdefault(tid, []).append(normalised)
        else:
            # Fuzzy match against all symptom maps
            all_maps = await SymptomTreatmentMap.find().to_list()
            symptom_names = [m.symptom for m in all_maps]
            result = process.extractOne(normalised, symptom_names, scorer=fuzz.WRatio, score_cutoff=70)
            if result:
                matched_symptom, _, idx = result
                mapping = all_maps[idx]
                for tid, score in zip(mapping.treatment_ids, mapping.relevance_scores):
                    adjusted_score = score * 0.8  # penalty for fuzzy match
                    if tid not in all_treatment_ids or all_treatment_ids[tid] < adjusted_score:
                        all_treatment_ids[tid] = adjusted_score
                    matched_symptoms_map.setdefault(tid, []).append(normalised)

    if not all_treatment_ids:
        # Fallback: text search
        return await _text_search_treatments(request.symptoms, request.max_results)

    # Fetch treatments and build response
    results = []
    sorted_ids = sorted(all_treatment_ids.items(), key=lambda x: x[1], reverse=True)

    for treatment_id, score in sorted_ids[: request.max_results]:
        treatment = await AltTreatment.find_one(
            AltTreatment.id == treatment_id,
            AltTreatment.is_deleted == False,  # noqa: E712
        )
        if treatment:
            results.append(TreatmentSuggestionResponse(
                treatment=_treatment_to_response(treatment),
                relevance_score=round(score, 3),
                matched_symptoms=matched_symptoms_map.get(treatment_id, []),
            ))

    return results


async def _text_search_treatments(
    symptoms: List[str],
    limit: int,
) -> List[TreatmentSuggestionResponse]:
    """Fallback: MongoDB text search for treatments."""
    query_str = " ".join(symptoms)
    treatments = await AltTreatment.find(
        {"$text": {"$search": query_str}},
        AltTreatment.is_deleted == False,  # noqa: E712
    ).limit(limit).to_list()

    return [
        TreatmentSuggestionResponse(
            treatment=_treatment_to_response(t),
            relevance_score=0.5,
            matched_symptoms=symptoms,
        )
        for t in treatments
    ]


async def get_treatment(treatment_id: UUID) -> AltTreatmentResponse:
    treatment = await AltTreatment.find_one(
        AltTreatment.id == treatment_id,
        AltTreatment.is_deleted == False,  # noqa: E712
    )
    if not treatment:
        raise NotFoundError("Treatment")
    return _treatment_to_response(treatment)


async def list_treatments(
    category: Optional[str] = None,
    limit: int = 20,
) -> List[AltTreatmentResponse]:
    query = AltTreatment.find(AltTreatment.is_deleted == False)  # noqa: E712
    if category:
        query = query.find(AltTreatment.category == category)
    treatments = await query.limit(limit).to_list()
    return [_treatment_to_response(t) for t in treatments]


def _treatment_to_response(t: AltTreatment) -> AltTreatmentResponse:
    return AltTreatmentResponse(
        id=t.id,
        name=t.name,
        category=t.category,
        description=t.description,
        benefits=t.benefits,
        contraindications=t.contraindications,
        evidence_level=t.evidence_level,
        references=t.references,
        is_verified=t.is_verified,
    )
