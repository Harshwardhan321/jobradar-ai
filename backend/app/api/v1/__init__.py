from fastapi import APIRouter

from app.api.v1.applications import router as applications_router
from app.api.v1.ingestion_runs import router as ingestion_runs_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.profiles import router as profiles_router
from app.api.v1.skills import router as skills_router
from app.api.v1.sources import router as sources_router

router = APIRouter(prefix="/api/v1")
router.include_router(profiles_router)
router.include_router(applications_router)
router.include_router(jobs_router)
router.include_router(sources_router)
router.include_router(ingestion_runs_router)
router.include_router(skills_router)
