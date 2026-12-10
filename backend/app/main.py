"""Ghost Paper FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, engine
from app.routers import (
    audit,
    auth,
    csv_import,
    leak_detection,
    offline,
    papers,
    questions,
    release,
    trustees,
    users,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure MySQL tables exist (never auto-seeds 3,000 rows on startup)
    Base.metadata.create_all(bind=engine)
    yield


settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Secure, Resilient and Traceable Examination Ecosystem for Fair Assessment, "
        "Controlled Information Disclosure and Intelligent Leak Attribution."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(csv_import.router)
app.include_router(questions.router)
app.include_router(papers.router)
app.include_router(trustees.router)
app.include_router(release.router)
app.include_router(offline.router)
app.include_router(audit.router)
app.include_router(leak_detection.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": settings.APP_NAME, "version": settings.APP_VERSION}
