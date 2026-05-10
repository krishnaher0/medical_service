"""
services/notification_service.py
FCM push notifications (Firebase), SMS (Twilio), email stubs.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional
from uuid import UUID

from core.config import settings

logger = logging.getLogger(__name__)

# ── Firebase Admin SDK initialisation ─────────────────────────────────────────
_firebase_app = None


def _get_firebase_app():
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app
    try:
        import firebase_admin
        from firebase_admin import credentials

        if not firebase_admin._apps:
            cred = credentials.Certificate(settings.FIREBASE_CREDENTIALS_PATH)
            _firebase_app = firebase_admin.initialize_app(cred)
        else:
            _firebase_app = firebase_admin.get_app()
    except Exception as exc:
        logger.warning("Firebase Admin SDK not initialised: %s", exc)
        _firebase_app = None
    return _firebase_app


# ── FCM Push Notifications ─────────────────────────────────────────────────────

async def send_push_notification(
    user_id: UUID,
    title: str,
    body: str,
    data: Optional[Dict[str, Any]] = None,
) -> bool:
    """
    Send an FCM push notification to a user's device.
    Looks up the user's FCM token from the database.
    Returns True on success, False on failure.
    """
    from models.user import User

    user = await User.find_one(User.id == user_id)
    if not user or not user.fcm_token:
        logger.debug("No FCM token for user %s — skipping push.", user_id)
        return False

    return await send_push_to_token(
        token=user.fcm_token,
        title=title,
        body=body,
        data=data,
    )


async def send_push_to_token(
    token: str,
    title: str,
    body: str,
    data: Optional[Dict[str, Any]] = None,
) -> bool:
    """Send FCM push to a specific device token."""
    import asyncio

    def _send() -> bool:
        try:
            from firebase_admin import messaging

            _get_firebase_app()
            message = messaging.Message(
                notification=messaging.Notification(title=title, body=body),
                data={k: str(v) for k, v in (data or {}).items()},
                token=token,
            )
            response = messaging.send(message)
            logger.debug("FCM sent: %s", response)
            return True
        except Exception as exc:
            logger.error("FCM push failed: %s", exc)
            return False

    return await asyncio.to_thread(_send)


async def send_push_to_multiple(
    tokens: list[str],
    title: str,
    body: str,
    data: Optional[Dict[str, Any]] = None,
) -> int:
    """Send FCM push to multiple device tokens. Returns success count."""
    import asyncio

    def _send_multi() -> int:
        try:
            from firebase_admin import messaging

            _get_firebase_app()
            messages = [
                messaging.Message(
                    notification=messaging.Notification(title=title, body=body),
                    data={k: str(v) for k, v in (data or {}).items()},
                    token=token,
                )
                for token in tokens
            ]
            batch_response = messaging.send_each(messages)
            success = sum(1 for r in batch_response.responses if r.success)
            logger.info("FCM batch: %d/%d sent.", success, len(tokens))
            return success
        except Exception as exc:
            logger.error("FCM batch push failed: %s", exc)
            return 0

    return await asyncio.to_thread(_send_multi)


# ── SMS via Twilio ─────────────────────────────────────────────────────────────

async def send_sms(to: str, body: str) -> bool:
    """Send an SMS via Twilio. Returns True on success."""
    import asyncio

    def _send() -> bool:
        try:
            from twilio.rest import Client

            client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
            message = client.messages.create(
                body=body,
                from_=settings.TWILIO_FROM_NUMBER,
                to=to,
            )
            logger.info("SMS sent to %s: SID=%s", to, message.sid)
            return True
        except Exception as exc:
            logger.error("SMS send failed to %s: %s", to, exc)
            return False

    return await asyncio.to_thread(_send)


# ── Email (stub — integrate SendGrid/SES as needed) ───────────────────────────

async def send_email(to: str, subject: str, body: str) -> bool:
    """
    Send an email. Currently logs the email (stub).
    Replace with SendGrid/AWS SES integration as needed.
    """
    logger.info("EMAIL to=%s subject='%s' body_len=%d", to, subject, len(body))
    # TODO: integrate email provider
    return True


# ── FCM Token Registration ─────────────────────────────────────────────────────

async def register_fcm_token(user_id: UUID, token: str) -> None:
    """Update a user's FCM device token."""
    from models.user import User

    user = await User.find_one(User.id == user_id)
    if user:
        user.fcm_token = token
        await user.save()
        logger.info("FCM token updated for user %s", user_id)
