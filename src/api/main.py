from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes import analytics, audit, conversations, evaluations, health, policies, reviews
from src.config import get_settings
from src.database import SessionLocal, init_db
from src.services.safety_detector import load_ml_bundle
from src.services.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    init_db()
    load_ml_bundle()
    if settings.auto_seed_db:
        db = SessionLocal()
        try:
            seed_database(db, include_sample_conversations=True)
        finally:
            db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=(
            "Continuous safety auditing and invariant verification framework for autonomous voice agents "
            "operating at 100,000+ daily conversations."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(conversations.router)
    app.include_router(policies.router)
    app.include_router(evaluations.router)
    app.include_router(reviews.router)
    app.include_router(analytics.router)
    app.include_router(audit.router)
    return app


app = create_app()
