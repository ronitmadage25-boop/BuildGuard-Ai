from fastapi import APIRouter

from app.api.v1.endpoints.audit_logs import router as audit_logs_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.bookings import router as bookings_router
from app.api.v1.endpoints.calling import router as calling_router
from app.api.v1.endpoints.construction import router as construction_router
from app.api.v1.endpoints.customers import router as customers_router
from app.api.v1.endpoints.dashboard import router as dashboard_router
from app.api.v1.endpoints.employees import router as employees_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.leads import router as leads_router
from app.api.v1.endpoints.projects import router as projects_router
from app.api.v1.endpoints.properties import router as properties_router
from app.api.v1.endpoints.transcription import router as transcription_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(employees_router)
api_v1_router.include_router(projects_router)
api_v1_router.include_router(properties_router)
api_v1_router.include_router(customers_router)
api_v1_router.include_router(leads_router)
api_v1_router.include_router(construction_router)
api_v1_router.include_router(bookings_router)
api_v1_router.include_router(calling_router)
api_v1_router.include_router(transcription_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(audit_logs_router)
