"""Version 1 API router registry."""

from fastapi import APIRouter

from app.api.v1.analysis import router as analysis_router
from app.api.v1.chat import router as chat_router
from app.api.v1.contribution import router as contribution_router
from app.api.v1.health import router as health_router
from app.api.v1.quality import router as quality_router
from app.api.v1.repositories import router as repositories_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(repositories_router)
api_v1_router.include_router(analysis_router)
api_v1_router.include_router(chat_router)
api_v1_router.include_router(contribution_router)
api_v1_router.include_router(quality_router)
