from fastapi import APIRouter

from app.routes import auth, business, chats, datasets, health, jobs, marketplace, memories, onboarding

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(business.router)
api_router.include_router(onboarding.router)
api_router.include_router(datasets.router)
api_router.include_router(chats.router)
api_router.include_router(jobs.router)
api_router.include_router(memories.router)
api_router.include_router(marketplace.router)
