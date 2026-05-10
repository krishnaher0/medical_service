"""
services/blood_bank_service.py
Blood bank geosearch, compatibility matrix, donor matching, emergency requests.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
from uuid import UUID

from core.exceptions import BadRequestError, ConflictError, NotFoundError
from core.utils import decrypt_phi, encrypt_phi
from models.blood_bank import BloodBank, BloodInventory, BloodRequest, DonorProfile
from schemas.blood_bank import (
    BloodBankResponse,
    BloodInventoryResponse,
    BloodRequestCreate,
    BloodRequestResponse,
    DonorProfileCreate,
    DonorProfileResponse,
)

logger = logging.getLogger(__name__)

# ── Blood Compatibility Matrix ─────────────────────────────────────────────────
# Key: donor blood group → set of compatible recipient blood groups
COMPATIBILITY_MATRIX: Dict[str, Set[str]] = {
    "O-":  {"O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"},  # universal donor
    "O+":  {"O+", "A+", "B+", "AB+"},
    "A-":  {"A-", "A+", "AB-", "AB+"},
    "A+":  {"A+", "AB+"},
    "B-":  {"B-", "B+", "AB-", "AB+"},
    "B+":  {"B+", "AB+"},
    "AB-": {"AB-", "AB+"},
    "AB+": {"AB+"},  # can only donate to AB+
}

# Reverse: recipient → compatible donor groups
RECIPIENT_COMPATIBLE_DONORS: Dict[str, Set[str]] = {
    "AB+": {"O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"},  # universal recipient
    "AB-": {"O-", "A-", "B-", "AB-"},
    "A+":  {"O-", "O+", "A-", "A+"},
    "A-":  {"O-", "A-"},
    "B+":  {"O-", "O+", "B-", "B+"},
    "B-":  {"O-", "B-"},
    "O+":  {"O-", "O+"},
    "O-":  {"O-"},
}

MIN_DAYS_BETWEEN_DONATIONS = 56


async def find_nearby_blood_banks(
    latitude: float,
    longitude: float,
    radius_km: float = 25.0,
    blood_group: Optional[str] = None,
) -> List[BloodBankResponse]:
    """
    Find blood banks within radius_km using MongoDB $geoNear.
    Optionally filter by blood group availability.
    """
    from core.database import get_database

    db = get_database()
    pipeline = [
        {
            "$geoNear": {
                "near": {"type": "Point", "coordinates": [longitude, latitude]},
                "distanceField": "distance_meters",
                "maxDistance": radius_km * 1000,
                "spherical": True,
                "query": {"is_active": True, "is_deleted": False},
            }
        },
        {"$limit": 20},
    ]

    results = []
    async for doc in db["blood_banks"].aggregate(pipeline):
        bank_id = doc["_id"]

        # Filter by blood group availability if requested
        if blood_group:
            inventory = await BloodInventory.find_one(
                BloodInventory.blood_bank_id == bank_id,
                BloodInventory.blood_group == blood_group,
            )
            if not inventory or inventory.units_available <= 0:
                continue

        results.append(BloodBankResponse(
            id=bank_id,
            name=doc.get("name", ""),
            address=doc.get("address", ""),
            phone=doc.get("phone", ""),
            email=doc.get("email"),
            is_active=doc.get("is_active", True),
            operating_hours=doc.get("operating_hours"),
            accepts_walk_in=doc.get("accepts_walk_in", True),
            distance_km=round(doc.get("distance_meters", 0) / 1000, 2),
        ))

    return results


async def get_bank_inventory(bank_id: UUID) -> List[BloodInventoryResponse]:
    """Get blood inventory for a specific bank."""
    inventory = await BloodInventory.find(
        BloodInventory.blood_bank_id == bank_id
    ).to_list()
    return [
        BloodInventoryResponse(
            blood_group=i.blood_group,
            units_available=i.units_available,
            units_reserved=i.units_reserved,
            last_updated=i.last_updated,
        )
        for i in inventory
    ]


async def create_blood_request(
    requester_user_id: UUID,
    data: BloodRequestCreate,
) -> BloodRequestResponse:
    """Create a blood request and notify eligible donors for emergency requests."""
    hospital_location = None
    if data.hospital_latitude and data.hospital_longitude:
        hospital_location = {
            "type": "Point",
            "coordinates": [data.hospital_longitude, data.hospital_latitude],
        }

    request = BloodRequest(
        requester_user_id=requester_user_id,
        patient_name=data.patient_name,
        blood_group=data.blood_group,
        units_needed=data.units_needed,
        urgency=data.urgency,
        hospital_name=data.hospital_name,
        hospital_location=hospital_location,
        notes=data.notes,
    )
    await request.insert()

    notified_count = 0
    if data.urgency == "emergency" and hospital_location:
        notified_count = await _notify_eligible_donors(
            request=request,
            latitude=data.hospital_latitude,  # type: ignore[arg-type]
            longitude=data.hospital_longitude,  # type: ignore[arg-type]
        )

    return BloodRequestResponse(
        id=request.id,
        requester_user_id=request.requester_user_id,
        blood_group=request.blood_group,
        units_needed=request.units_needed,
        urgency=request.urgency,
        hospital_name=request.hospital_name,
        status=request.status,
        notified_donor_count=notified_count,
        created_at=request.created_at,
    )


async def _notify_eligible_donors(
    request: BloodRequest,
    latitude: float,
    longitude: float,
    radius_km: float = 50.0,
) -> int:
    """
    Find eligible donors (compatible blood group, last donation > 56 days ago,
    within radius) and send FCM notifications. First-accept wins.
    """
    from core.database import get_database
    from services.notification_service import send_push_notification

    compatible_groups = list(RECIPIENT_COMPATIBLE_DONORS.get(request.blood_group, set()))
    cutoff_date = datetime.utcnow() - timedelta(days=MIN_DAYS_BETWEEN_DONATIONS)

    db = get_database()
    pipeline = [
        {
            "$geoNear": {
                "near": {"type": "Point", "coordinates": [longitude, latitude]},
                "distanceField": "distance_meters",
                "maxDistance": radius_km * 1000,
                "spherical": True,
                "query": {
                    "blood_group": {"$in": compatible_groups},
                    "is_available_to_donate": True,
                    "is_eligible": True,
                    "is_deleted": False,
                    "$or": [
                        {"last_donation_date": None},
                        {"last_donation_date": {"$lt": cutoff_date}},
                    ],
                },
            }
        },
        {"$limit": 10},
    ]

    notified_ids = []
    async for doc in db["donor_profiles"].aggregate(pipeline):
        user_id = doc.get("user_id")
        if user_id:
            await send_push_notification(
                user_id=user_id,
                title="Urgent Blood Needed",
                body=f"{request.blood_group} blood needed at {request.hospital_name or 'nearby hospital'}",
                data={
                    "request_id": str(request.id),
                    "type": "blood_request",
                    "blood_group": request.blood_group,
                },
            )
            notified_ids.append(user_id)

    if notified_ids:
        request.notified_donor_ids = notified_ids
        await request.save()

    return len(notified_ids)


async def accept_blood_request(request_id: UUID, donor_user_id: UUID) -> BloodRequestResponse:
    """Donor accepts a blood request (first-accept wins)."""
    request = await BloodRequest.find_one(
        BloodRequest.id == request_id,
        BloodRequest.status == "open",
    )
    if not request:
        raise NotFoundError("Blood request (may already be fulfilled)")

    request.accepted_donor_id = donor_user_id
    request.status = "fulfilled"
    request.fulfilled_at = datetime.utcnow()
    await request.save()

    return BloodRequestResponse(
        id=request.id,
        requester_user_id=request.requester_user_id,
        blood_group=request.blood_group,
        units_needed=request.units_needed,
        urgency=request.urgency,
        hospital_name=request.hospital_name,
        status=request.status,
        created_at=request.created_at,
    )


async def create_donor_profile(
    user_id: UUID, data: DonorProfileCreate
) -> DonorProfileResponse:
    """Create or update a donor profile."""
    existing = await DonorProfile.find_one(DonorProfile.user_id == user_id)
    if existing:
        raise ConflictError("Donor profile already exists. Use PATCH to update.")

    location = None
    if data.latitude and data.longitude:
        location = {"type": "Point", "coordinates": [data.longitude, data.latitude]}

    donor = DonorProfile(
        user_id=user_id,
        blood_group=data.blood_group,
        is_available_to_donate=data.is_available_to_donate,
        location=location,
        notification_radius_km=data.notification_radius_km,
        medical_conditions=data.medical_conditions,
    )
    await donor.insert()
    return _donor_to_response(donor)


async def get_donor_profile(user_id: UUID) -> DonorProfileResponse:
    donor = await DonorProfile.find_one(DonorProfile.user_id == user_id)
    if not donor:
        raise NotFoundError("Donor profile")
    return _donor_to_response(donor)


def get_compatible_donors(recipient_group: str) -> List[str]:
    """Return list of blood groups that can donate to the given recipient group."""
    return list(RECIPIENT_COMPATIBLE_DONORS.get(recipient_group, set()))


def _donor_to_response(d: DonorProfile) -> DonorProfileResponse:
    return DonorProfileResponse(
        id=d.id,
        user_id=d.user_id,
        blood_group=d.blood_group,
        is_available_to_donate=d.is_available_to_donate,
        last_donation_date=d.last_donation_date,
        total_donations=d.total_donations,
        is_eligible=d.is_eligible,
        notification_radius_km=d.notification_radius_km,
        created_at=d.created_at,
    )
