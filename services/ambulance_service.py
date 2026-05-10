"""
services/ambulance_service.py
Nearest ambulance lookup, ETA calculation, emergency request management.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from core.exceptions import BadRequestError, NotFoundError
from models.ambulance import Ambulance, AmbulanceLocation, EmergencyRequest
from schemas.ambulance import (
    AmbulanceResponse,
    EmergencyRequestCreate,
    EmergencyRequestResponse,
    LocationUpdatePayload,
)

logger = logging.getLogger(__name__)

# Average ambulance speed for ETA estimation (km/h)
AVG_SPEED_KMH = 40.0


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in km between two coordinates."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


async def find_nearest_ambulances(
    latitude: float,
    longitude: float,
    radius_km: float = 20.0,
    limit: int = 5,
) -> List[AmbulanceResponse]:
    """
    Find available ambulances within radius_km using MongoDB $nearSphere.
    Returns list sorted by distance ascending.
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
                "query": {"is_available": True, "is_active": True, "is_deleted": False},
            }
        },
        {"$limit": limit},
    ]

    results = []
    async for doc in db["ambulances"].aggregate(pipeline):
        distance_km = doc.get("distance_meters", 0) / 1000
        eta_minutes = (distance_km / AVG_SPEED_KMH) * 60
        results.append(AmbulanceResponse(
            id=doc["_id"],
            registration_number=doc.get("registration_number", ""),
            vehicle_type=doc.get("vehicle_type", "basic"),
            hospital_name=doc.get("hospital_name"),
            is_available=doc.get("is_available", True),
            equipment=doc.get("equipment", []),
            distance_km=round(distance_km, 2),
            eta_minutes=round(eta_minutes, 1),
        ))

    return results


async def create_emergency_request(
    patient_user_id: UUID,
    data: EmergencyRequestCreate,
) -> EmergencyRequestResponse:
    """Create an emergency request and notify nearest available ambulance."""
    pickup_geojson = data.pickup_location.to_geojson()
    dest_geojson = data.destination_location.to_geojson() if data.destination_location else None

    request = EmergencyRequest(
        patient_user_id=patient_user_id,
        pickup_location=pickup_geojson,
        destination_location=dest_geojson,
        pickup_address=data.pickup_address,
        destination_address=data.destination_address,
        emergency_type=data.emergency_type,
        notes=data.notes,
    )
    await request.insert()

    # Find nearest ambulance and auto-assign
    lat = data.pickup_location.latitude
    lon = data.pickup_location.longitude
    nearby = await find_nearest_ambulances(lat, lon, radius_km=20.0, limit=1)

    if nearby:
        ambulance = await Ambulance.find_one(Ambulance.id == nearby[0].id)
        if ambulance:
            request.ambulance_id = ambulance.id
            request.driver_user_id = ambulance.driver_user_id
            request.status = "accepted"
            request.accepted_at = datetime.utcnow()
            request.estimated_arrival_minutes = nearby[0].eta_minutes
            request.distance_km = nearby[0].distance_km
            ambulance.is_available = False
            await ambulance.save()
            await request.save()

            # Notify driver via FCM
            from services.notification_service import send_push_notification
            await send_push_notification(
                user_id=ambulance.driver_user_id,
                title="Emergency Request",
                body=f"New emergency at {data.pickup_address or 'unknown location'}",
                data={"request_id": str(request.id), "type": "emergency_request"},
            )

    return _request_to_response(request)


async def update_ambulance_location(
    ambulance_id: UUID,
    payload: LocationUpdatePayload,
) -> None:
    """
    Store a location ping and broadcast to the tracking room via WebSocket.
    """
    from ws_handlers.manager import ws_manager

    location_doc = AmbulanceLocation(
        ambulance_id=ambulance_id,
        booking_id=UUID(payload.booking_id) if payload.booking_id else None,
        location={"type": "Point", "coordinates": [payload.longitude, payload.latitude]},
        speed_kmh=payload.speed_kmh,
        heading_degrees=payload.heading_degrees,
    )
    await location_doc.insert()

    # Update ambulance's current location
    ambulance = await Ambulance.find_one(Ambulance.id == ambulance_id)
    if ambulance:
        ambulance.location = location_doc.location
        await ambulance.save()

    # Broadcast to patient tracking room
    if payload.booking_id:
        room_id = f"track:{payload.booking_id}"
        await ws_manager.broadcast(room_id, {
            "ambulance_id": str(ambulance_id),
            "longitude": payload.longitude,
            "latitude": payload.latitude,
            "speed_kmh": payload.speed_kmh,
            "heading_degrees": payload.heading_degrees,
            "timestamp": datetime.utcnow().isoformat(),
        })


async def complete_request(request_id: UUID, driver_user_id: UUID) -> EmergencyRequestResponse:
    """Mark an emergency request as completed."""
    request = await EmergencyRequest.find_one(
        EmergencyRequest.id == request_id,
        EmergencyRequest.driver_user_id == driver_user_id,
    )
    if not request:
        raise NotFoundError("Emergency request")

    request.status = "completed"
    request.completed_at = datetime.utcnow()
    await request.save()

    # Free up ambulance
    if request.ambulance_id:
        ambulance = await Ambulance.find_one(Ambulance.id == request.ambulance_id)
        if ambulance:
            ambulance.is_available = True
            await ambulance.save()

    return _request_to_response(request)


async def get_request(request_id: UUID, user_id: UUID) -> EmergencyRequestResponse:
    request = await EmergencyRequest.find_one(
        EmergencyRequest.id == request_id,
    )
    if not request:
        raise NotFoundError("Emergency request")
    if request.patient_user_id != user_id and request.driver_user_id != user_id:
        raise NotFoundError("Emergency request")
    return _request_to_response(request)


def _request_to_response(r: EmergencyRequest) -> EmergencyRequestResponse:
    return EmergencyRequestResponse(
        id=r.id,
        patient_user_id=r.patient_user_id,
        ambulance_id=r.ambulance_id,
        status=r.status,
        emergency_type=r.emergency_type,
        pickup_address=r.pickup_address,
        destination_address=r.destination_address,
        estimated_arrival_minutes=r.estimated_arrival_minutes,
        distance_km=r.distance_km,
        requested_at=r.requested_at,
        accepted_at=r.accepted_at,
        arrived_at=r.arrived_at,
        completed_at=r.completed_at,
    )
