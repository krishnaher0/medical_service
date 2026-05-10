"""
api/router.py
Central APIRouter that registers all feature routers under /api/v1.
"""
from __future__ import annotations

from fastapi import APIRouter

from api.v1 import (
    auth,
    profile,
    history,
    medicine,
    ambulance,
    blood_bank,
    reports,
    alt_treatment,
    goals,
    rewards,
    chat,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(history.router)
api_router.include_router(medicine.router)
api_router.include_router(ambulance.router)
api_router.include_router(blood_bank.router)
api_router.include_router(reports.router)
api_router.include_router(alt_treatment.router)
api_router.include_router(goals.router)
api_router.include_router(rewards.router)
api_router.include_router(chat.router)
