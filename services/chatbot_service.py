"""
services/chatbot_service.py
Context builder, OpenAI streaming call, intent classification.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from typing import Any, AsyncGenerator, Dict, List, Optional
from uuid import UUID

from openai import AsyncOpenAI

from core.config import settings
from core.exceptions import ServiceUnavailableError
from models.chat import ChatMessage, ChatSession

logger = logging.getLogger(__name__)

INTENT_LABELS = [
    "symptom_query",
    "medication_question",
    "emotional_support",
    "goal_setting",
    "emergency",
    "general",
]


# ── Context Builder ────────────────────────────────────────────────────────────

async def build_context(user_id: UUID, session_id: UUID) -> str:
    """
    Build a context string (< 1500 tokens) from:
    - User's active conditions
    - Active medicines
    - Today's goals
    - Top 3 health insights
    - Last 5 chat messages
    """
    parts: List[str] = []

    # Active conditions
    from models.health_profile import HealthCondition
    conditions = await HealthCondition.find(
        HealthCondition.user_id == user_id,
        HealthCondition.is_active == True,  # noqa: E712
        HealthCondition.is_deleted == False,  # noqa: E712
    ).limit(5).to_list()
    if conditions:
        cond_names = ", ".join(c.condition_name for c in conditions)
        parts.append(f"Active conditions: {cond_names}.")

    # Active medicines
    from models.medicine import Reminder
    reminders = await Reminder.find(
        Reminder.user_id == user_id,
        Reminder.is_active == True,  # noqa: E712
        Reminder.is_deleted == False,  # noqa: E712
    ).limit(5).to_list()
    if reminders:
        med_names = ", ".join(r.medicine_name for r in reminders)
        parts.append(f"Current medications: {med_names}.")

    # Today's goals
    from models.goals import Goal
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    goals = await Goal.find(
        Goal.user_id == user_id,
        Goal.date >= today_start,
        Goal.is_deleted == False,  # noqa: E712
    ).limit(5).to_list()
    if goals:
        goal_titles = ", ".join(
            f"{g.title} ({'done' if g.is_completed else 'pending'})" for g in goals
        )
        parts.append(f"Today's goals: {goal_titles}.")

    # Top 3 insights
    from models.health_history import HealthInsight
    insights = await HealthInsight.find(
        HealthInsight.user_id == user_id,
        HealthInsight.is_deleted == False,  # noqa: E712
    ).sort(-HealthInsight.confidence).limit(3).to_list()
    if insights:
        insight_texts = " | ".join(i.title for i in insights)
        parts.append(f"Recent health insights: {insight_texts}.")

    # Last 5 chat messages
    recent_messages = await ChatMessage.find(
        ChatMessage.session_id == session_id,
        ChatMessage.is_deleted == False,  # noqa: E712
    ).sort(-ChatMessage.created_at).limit(5).to_list()
    recent_messages.reverse()

    if recent_messages:
        history = "\n".join(
            f"{m.role.upper()}: {m.content[:200]}" for m in recent_messages
        )
        parts.append(f"Recent conversation:\n{history}")

    context = "\n".join(parts)

    # Truncate to ~1400 tokens (rough estimate: 4 chars/token)
    max_chars = 5600
    if len(context) > max_chars:
        context = context[:max_chars] + "\n[Context truncated]"

    return context


# ── Intent Classification ──────────────────────────────────────────────────────

async def classify_intent(message: str) -> str:
    """
    Run a cheap LLM call to classify the user's intent.
    Returns one of the INTENT_LABELS.
    """
    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    labels_str = ", ".join(INTENT_LABELS)
    prompt = (
        f"Classify this message into exactly one category: {labels_str}.\n"
        f"Message: {message[:500]}\n"
        f"Reply with only the category name."
    )
    try:
        response = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=20,
            temperature=0,
        )
        intent = response.choices[0].message.content.strip().lower()
        if intent in INTENT_LABELS:
            return intent
    except Exception as exc:
        logger.warning("Intent classification failed: %s", exc)
    return "general"


# ── Streaming Chat ─────────────────────────────────────────────────────────────

async def stream_chat_response(
    user_id: UUID,
    session_id: UUID,
    user_message: str,
) -> AsyncGenerator[str, None]:
    """
    Stream an AI response as SSE chunks.
    After streaming, saves the full message and classifies intent.
    """
    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    # Build context
    context = await build_context(user_id, session_id)

    system_prompt = (
        "You are a compassionate, knowledgeable medical assistant. "
        "Provide helpful health information but always recommend consulting a doctor for medical decisions. "
        "Be concise, warm, and supportive.\n\n"
        f"User Health Context:\n{context}"
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]

    full_response = ""
    actions: List[Dict[str, Any]] = []

    try:
        stream = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=messages,
            max_tokens=settings.OPENAI_MAX_TOKENS,
            temperature=0.7,
            stream=True,
        )

        async for chunk in stream:
            delta = chunk.choices[0].delta.content or ""
            if delta:
                full_response += delta
                sse_chunk = json.dumps({"delta": delta, "done": False})
                yield f"data: {sse_chunk}\n\n"

    except Exception as exc:
        logger.error("OpenAI streaming failed: %s", exc)
        error_chunk = json.dumps({"delta": "I'm having trouble responding right now. Please try again.", "done": False})
        yield f"data: {error_chunk}\n\n"
        full_response = "Service temporarily unavailable."

    # Classify intent
    intent = await classify_intent(user_message)

    # Build actions based on intent
    if intent == "emergency":
        actions.append({"type": "emergency_banner"})

    if intent == "goal_setting":
        try:
            from services.goals_service import create_from_chat
            goal = await create_from_chat(user_id=user_id, message=user_message)
            if goal:
                actions.append({"type": "goal_created", "goal_id": str(goal.id)})
        except Exception as exc:
            logger.warning("Goal creation from chat failed: %s", exc)

    # Final SSE chunk
    final_chunk = json.dumps({"delta": "", "done": True, "actions": actions})
    yield f"data: {final_chunk}\n\n"

    # Save message to MongoDB asynchronously
    asyncio.create_task(
        _save_assistant_message(
            session_id=session_id,
            user_id=user_id,
            content=full_response,
            intent=intent,
            actions=actions,
        )
    )


async def _save_assistant_message(
    session_id: UUID,
    user_id: UUID,
    content: str,
    intent: str,
    actions: List[Dict[str, Any]],
) -> None:
    """Persist the assistant's response to MongoDB."""
    try:
        msg = ChatMessage(
            session_id=session_id,
            user_id=user_id,
            role="assistant",
            content=content,
            intent=intent,  # type: ignore[arg-type]
            actions=actions,
            model_used=settings.OPENAI_MODEL,
        )
        await msg.insert()

        # Update session metadata
        session = await ChatSession.find_one(ChatSession.id == session_id)
        if session:
            session.message_count += 1
            session.last_message_at = datetime.utcnow()
            await session.save()
    except Exception as exc:
        logger.error("Failed to save assistant message: %s", exc)


# ── Session Management ─────────────────────────────────────────────────────────

async def get_or_create_session(
    user_id: UUID,
    session_id: Optional[UUID] = None,
) -> ChatSession:
    """Get an existing session or create a new one."""
    if session_id:
        session = await ChatSession.find_one(
            ChatSession.id == session_id,
            ChatSession.user_id == user_id,
            ChatSession.is_deleted == False,  # noqa: E712
        )
        if session:
            return session

    session = ChatSession(user_id=user_id)
    await session.insert()
    return session


async def save_user_message(
    session_id: UUID,
    user_id: UUID,
    content: str,
) -> ChatMessage:
    """Save the user's message to MongoDB."""
    msg = ChatMessage(
        session_id=session_id,
        user_id=user_id,
        role="user",
        content=content,
    )
    await msg.insert()
    return msg
