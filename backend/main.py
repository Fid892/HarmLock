import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

if __package__:
    from .auth_router import is_email_delivery_configured, router as auth_router
    from .database import Base, engine, get_database_backend, get_db
    from . import models  # noqa: F401 - register SQLAlchemy models before create_all
else:
    from auth_router import is_email_delivery_configured, router as auth_router
    from database import Base, engine, get_database_backend, get_db
    import models  # noqa: F401 - register SQLAlchemy models before create_all


def _parse_allowed_origins() -> list[str]:
    raw = os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure database tables exist on startup (SQLite dev DB or PostgreSQL).
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="HarmLock API",
    description="Backend API for HarmLock Cyberbullying Detection System",
    version="1.1.0",
    lifespan=lifespan,
)

# Allow the local React/Vite frontend to send HTTP-only cookies via CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept"],
)

# Register real authentication endpoints under /api/auth
app.include_router(auth_router)


@app.get("/", tags=["Health"])
def root():
    return {
        "message": "Welcome to HarmLock Backend",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "auth": "enabled",
        "database": get_database_backend(),
        "email_delivery_configured": is_email_delivery_configured(),
    }


@app.get("/health/db", tags=["Health"])
def database_health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1")).scalar_one()
        return {
            "status": "ok",
            "database": "connected",
            "backend": get_database_backend(),
        }
    except (SQLAlchemyError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed. Check backend configuration and ensure the database is running.",
        ) from exc
