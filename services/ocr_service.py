"""
services/ocr_service.py
Tesseract OCR pipeline: image → text → medicine name → OpenFDA → fuzzy match.
"""
from __future__ import annotations

import io
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
from PIL import Image
from rapidfuzz import fuzz, process

from core.config import settings

logger = logging.getLogger(__name__)

# Regex patterns to extract medicine names from OCR text
_MEDICINE_PATTERNS = [
    r"(?:tablet|capsule|syrup|injection|cream|ointment|drops|suspension)[s]?\s+([A-Za-z][A-Za-z0-9\s\-]+)",
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\s+(?:\d+\s*mg|\d+\s*ml|\d+\s*mcg)",
    r"(?:medicine|drug|medication):\s*([A-Za-z][A-Za-z0-9\s\-]+)",
    r"^([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)?)\s*\d",
]

# Expiry date patterns
_EXPIRY_PATTERNS = [
    r"(?:exp(?:iry)?|expiration|use\s+before|best\s+before)[:\s]+(\d{1,2}[\/\-]\d{2,4}(?:[\/\-]\d{2,4})?)",
    r"(?:exp|exp\.)\s*:?\s*(\d{2}[\/\-]\d{2,4})",
    r"(\d{2}[\/\-]\d{4})",
]


def extract_text_from_image(image_bytes: bytes) -> str:
    """Run Tesseract OCR on image bytes and return extracted text."""
    try:
        import pytesseract

        image = Image.open(io.BytesIO(image_bytes))
        # Preprocess: convert to grayscale for better OCR accuracy
        image = image.convert("L")
        text = pytesseract.image_to_string(image, config="--psm 6")
        logger.debug("OCR extracted %d characters.", len(text))
        return text
    except Exception as exc:
        logger.error("OCR failed: %s", exc)
        raise


def extract_medicine_name(ocr_text: str) -> Optional[str]:
    """
    Extract the most likely medicine name from OCR text using regex patterns.
    Returns the best candidate or None.
    """
    candidates: List[str] = []

    for pattern in _MEDICINE_PATTERNS:
        matches = re.findall(pattern, ocr_text, re.IGNORECASE | re.MULTILINE)
        candidates.extend(m.strip() for m in matches if len(m.strip()) > 2)

    if not candidates:
        # Fallback: take the first capitalised word sequence
        words = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b", ocr_text)
        candidates = [w for w in words if len(w) > 3]

    if not candidates:
        return None

    # Return the longest candidate (usually the full medicine name)
    return max(candidates, key=len)


def extract_expiry_date(ocr_text: str) -> Optional[str]:
    """Extract expiry date from OCR text."""
    for pattern in _EXPIRY_PATTERNS:
        match = re.search(pattern, ocr_text, re.IGNORECASE)
        if match:
            return match.group(1)
    return None


async def lookup_openfda(medicine_name: str) -> Dict[str, Any]:
    """
    Query the OpenFDA drug label API for a medicine name.
    Returns the first result or empty dict.
    """
    params: Dict[str, Any] = {
        "search": f'brand_name:"{medicine_name}"',
        "limit": 1,
    }
    if settings.OPENFDA_API_KEY:
        params["api_key"] = settings.OPENFDA_API_KEY

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(settings.OPENFDA_BASE_URL, params=params)
            if resp.status_code == 200:
                data = resp.json()
                results = data.get("results", [])
                if results:
                    result = results[0]
                    return {
                        "brand_name": result.get("openfda", {}).get("brand_name", []),
                        "generic_name": result.get("openfda", {}).get("generic_name", []),
                        "manufacturer": result.get("openfda", {}).get("manufacturer_name", []),
                        "warnings": result.get("warnings", [])[:3],
                        "indications": result.get("indications_and_usage", [])[:1],
                    }
    except Exception as exc:
        logger.warning("OpenFDA lookup failed for '%s': %s", medicine_name, exc)

    return {}


async def fuzzy_match_medicine(
    name: str,
    score_cutoff: int = 80,
) -> Tuple[Optional[str], float]:
    """
    Fuzzy-match a medicine name against the local Medicine collection.
    Returns (matched_name, confidence_score) or (None, 0.0).
    """
    from models.medicine import Medicine

    # Fetch all medicine names (cached in production via Redis)
    medicines = await Medicine.find(Medicine.is_deleted == False).to_list()  # noqa: E712
    if not medicines:
        return None, 0.0

    name_map = {m.name: m for m in medicines}
    all_names = list(name_map.keys())

    result = process.extractOne(
        name,
        all_names,
        scorer=fuzz.WRatio,
        score_cutoff=score_cutoff,
    )

    if result:
        matched_name, score, _ = result
        return matched_name, score / 100.0

    return None, 0.0


async def process_scan(
    image_bytes: bytes,
    user_id: str,
) -> Dict[str, Any]:
    """
    Full OCR pipeline:
    1. Extract text from image
    2. Extract medicine name
    3. OpenFDA lookup
    4. Fuzzy match against local DB
    Returns result dict.
    """
    ocr_text = extract_text_from_image(image_bytes)
    medicine_name = extract_medicine_name(ocr_text)
    expiry_date = extract_expiry_date(ocr_text)

    if not medicine_name:
        return {
            "medicine_name": None,
            "verified": False,
            "confidence": 0.0,
            "expiry_date": expiry_date,
            "warnings": [],
            "openfda_data": {},
        }

    # OpenFDA lookup
    openfda_data = await lookup_openfda(medicine_name)

    # Fuzzy match
    matched_name, confidence = await fuzzy_match_medicine(medicine_name)

    warnings: List[str] = openfda_data.get("warnings", [])

    return {
        "medicine_name": matched_name or medicine_name,
        "verified": matched_name is not None,
        "confidence": confidence,
        "expiry_date": expiry_date,
        "warnings": warnings,
        "openfda_data": openfda_data,
    }
