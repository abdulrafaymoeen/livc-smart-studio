"""
Server Routes Package for LIVC

Modular FastAPI route definitions.
"""
from .videos import router as videos_router
from .analysis import router as analysis_router
from .curation import router as curation_router
from .timeline import router as timeline_router
from .audio import router as audio_router
from .projects import router as projects_router

# Combine routers
from fastapi import APIRouter
router = APIRouter()
router.include_router(videos_router)
router.include_router(analysis_router)
router.include_router(curation_router)
router.include_router(timeline_router)
router.include_router(audio_router)
router.include_router(projects_router, prefix="/projects", tags=["projects"])
