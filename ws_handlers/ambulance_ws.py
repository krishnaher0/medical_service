"""
websockets/ambulance_ws.py
WebSocket handlers for ambulance location streaming.

Driver connects to:  WS /ws/ambulance/{ambulance_id}/stream
Patient connects to: WS /ws/track/{booking_id}
"""
from __future__ import annotations

import asyncio
import json
import logging
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ws_handlers.manager import ws_manager

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws/ambulance/{ambulance_id}/stream")
async def ambulance_stream(websocket: WebSocket, ambulance_id: str) -> None:
    """
    Ambulance driver endpoint.
    Receives location updates and broadcasts them to the patient's tracking room.
    """
    amb_uuid = UUID(ambulance_id)
    driver_room = f"driver:{ambulance_id}"
    await ws_manager.connect(websocket, driver_room)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                payload_data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({"error": "Invalid JSON"}))
                continue

            from schemas.ambulance import LocationUpdatePayload
            from services.ambulance_service import update_ambulance_location

            try:
                payload = LocationUpdatePayload(**payload_data)
                await update_ambulance_location(amb_uuid, payload)
                await websocket.send_text(json.dumps({"status": "ok"}))
            except Exception as exc:
                logger.error("Location update failed: %s", exc)
                await websocket.send_text(json.dumps({"error": str(exc)}))

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, driver_room)
        logger.info("Ambulance driver %s disconnected.", ambulance_id)


@router.websocket("/ws/track/{booking_id}")
async def track_ambulance(websocket: WebSocket, booking_id: str) -> None:
    """
    Patient tracking endpoint.
    Receives real-time location updates for a specific booking.
    """
    room_id = f"track:{booking_id}"
    await ws_manager.connect(websocket, room_id)

    # Start Redis subscriber for cross-process relay
    subscriber_task = asyncio.create_task(
        ws_manager.start_redis_subscriber(room_id)
    )

    try:
        # Keep connection alive; patient only receives, doesn't send
        while True:
            try:
                # Wait for any message (ping/pong or disconnect)
                await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
            except asyncio.TimeoutError:
                # Send keepalive ping
                await websocket.send_text(json.dumps({"type": "ping"}))

    except WebSocketDisconnect:
        pass
    finally:
        subscriber_task.cancel()
        ws_manager.disconnect(websocket, room_id)
        logger.info("Patient disconnected from tracking room %s.", room_id)
