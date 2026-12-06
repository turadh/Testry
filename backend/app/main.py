"""Testry HTTP API."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import apis, auth, automation, cases, dashboard, environments, projects, quality

settings = get_settings()
app = FastAPI(title="Testry", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
app.include_router(projects.router, prefix="/projects", tags=["projects"])
app.include_router(environments.router, prefix="/projects", tags=["environments"])
app.include_router(apis.router, prefix="/projects", tags=["apis"])
app.include_router(cases.router, tags=["cases"])
app.include_router(automation.router, tags=["automation"])
app.include_router(quality.router, tags=["quality"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
