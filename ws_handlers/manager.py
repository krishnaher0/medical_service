"""
websockets/manager.py
WebSocketManager: manages active connections keyed by room_id.
Uses Redis pub/sub to relay messages across worker processes.
"""
from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from typing import Dict, Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    """
    Manages WebSocket connections grouped by room_id.
    Broadcasts messages to all connections in a room.
    Uses Redis pub/sub for cross-process message relay.
    """

    def __init__(self) -> None:
        # room_id → set of active WebSocket connections
        self._rooms: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._pubsub_task: asyncio.Task | None = None  # type: ignore[type-arg]

    async def connect(self, websocket: WebSocket, room_id: str) -> None:
        """Accept a WebSocket connection and add it to a room."""
        await websocket.accept()
        self._rooms[room_id].add(websocket)
        logger.info("WebSocket connected to room '%s'. Total: %d", room_id, len(self._rooms[room_id]))

    def disconnect(self, websocket: WebSocket, room_id: str) -> None:
        """Remove a WebSocket from a room."""
        self._rooms[room_id].discard(websocket)
        if not self._rooms[room_id]:
            del self._rooms[room_id]
        logger.info("WebSocket disconnected from room '%s'.", room_id)

    async def broadcast(self, room_id: str, message: dict) -> None:
        """
        Send a JSON message to all connections in a room.
        Also publishes to Redis so other worker processes can relay it.
        """
        payload = json.dumps(message)

        # Publish to Redis for cross-process relay
        try:
            from core.redis import get_redis_pool
            redis = get_redis_pool()
            await redis.publish(f"ws:{room_id}", payload)
        except Exception as exc:
            logger.warning("Redis publish failed: %s", exc)

        # Send to local connections
        await self._send_to_room(room_id, payload)

    async def _send_to_room(self, room_id: str, payload: str) -> None:
        """Send raw payload to all local WebSocket connections in a room."""
        dead: Set[WebSocket] = set()
        for ws in list(self._rooms.get(room_id, set())):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.add(ws)

        for ws in dead:
            self._rooms[room_id].discard(ws)

    async def start_redis_subscriber(self, room_id: str) -> None:
        """
        Subscribe to Redis channel for a room and relay messages to local connections.
        Runs as a background task.
        """
        from core.redis import get_redis_pool
        import redis.asyncio as aioredis

        redis = get_redis_pool()
        pubsub = redis.pubsub()
        await pubsub.subscribe(f"ws:{room_id}")

        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    await self._send_to_room(room_id, message["data"])
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.unsubscribe(f"ws:{room_id}")
            await pubsub.aclose()


# Module-level singleton
ws_manager = WebSocketManager()
