
import logging
import os
from contextlib import asynccontextmanager
from typing import Dict, Literal

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

if __package__:
    from .auth_router import is_email_delivery_configured, router as auth_router
    from .database import Base, engine, get_database_backend, get_db
    from .evidence_reports_router import router as evidence_reports_router
    from . import models  # noqa: F401 - register SQLAlchemy models before create_all
    from .ml_service.inference import ModelLoadError, get_predictor
    from .youtube_integration import (
        YouTubeConfigurationError,
        run_youtube_detection_with_ml,
    )
else:
    from auth_router import is_email_delivery_configured, router as auth_router
    from database import Base, engine, get_database_backend, get_db
    from evidence_reports_router import router as evidence_reports_router
    import models  # noqa: F401 - register SQLAlchemy models before create_all
    from ml_service.inference import ModelLoadError, get_predictor
    from youtube_integration import (
        YouTubeConfigurationError,
        run_youtube_detection_with_ml,
    )

logger = logging.getLogger(__name__)

SeverityLabel = Literal["Neither", "Low", "Moderate", "Severe"]


def _parse_allowed_origins() -> list[str]:
    raw = os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,http://localhost:4173,http://127.0.0.1:4173",
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def _ensure_evidence_metadata_columns() -> None:
    """Safely add nullable evidence metadata columns on existing databases."""
    inspector = inspect(engine)
    if not inspector.has_table("evidence"):
        return

    existing_cols = {col["name"] for col in inspector.get_columns("evidence")}
    backend_name = get_database_backend()
    float_type = "DOUBLE PRECISION" if backend_name == "postgresql" else "REAL"
    col_defs = {
        "video_id": "VARCHAR(64)",
        "video_title": "VARCHAR(500)",
        "channel_id": "VARCHAR(128)",
        "channel_name": "VARCHAR(255)",
        "author_name": "VARCHAR(255)",
        "comment_url": "TEXT",
        "comment_published_at": "VARCHAR(100)",
        "ml_severity": "VARCHAR(32)",
        "ml_confidence": float_type,
        "classification": "VARCHAR(255)",
        "explanation": "TEXT",
    }
    with engine.begin() as conn:
        for col_name, col_type in col_defs.items():
            if col_name not in existing_cols:
                conn.execute(text(f"ALTER TABLE evidence ADD COLUMN {col_name} {col_type}"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure database tables and newer nullable evidence columns exist on startup.
    try:
        Base.metadata.create_all(bind=engine)
        _ensure_evidence_metadata_columns()
    except SQLAlchemyError as exc:
        logger.warning("Database initialization skipped/failed during startup: %s", exc)
    yield


class MLPredictRequest(BaseModel):
    text: str = Field(..., max_length=5000, description="Comment text to classify")

    @field_validator("text")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Comment text must not be empty.")
        return value


class MLPredictResponse(BaseModel):
    success: bool = True
    severity: SeverityLabel
    confidence: float = Field(..., ge=0.0, le=1.0)
    probabilities: Dict[SeverityLabel, float]


class YouTubeDetectRequest(BaseModel):
    person_name: str = Field(default="", max_length=200)
    channel_name: str = Field(default="", max_length=200)
    keyword: str = Field(default="", max_length=300)
    monitoring_mode: Literal["from-date", "daily"] = "from-date"
    from_date: str = Field(default="", max_length=20)
    max_videos: int = Field(default=3, ge=1, le=50)
    max_comments_per_video: int = Field(default=10, ge=1, le=1000)
    max_pages_per_video: int = Field(default=1, ge=1, le=10)
    comment_order: Literal["relevance", "time"] = "relevance"
    max_total_comment_pages: int = Field(default=5, ge=1, le=50)
    max_estimated_quota_units: int = Field(default=250, ge=100, le=10000)
    search_order: Literal["relevance", "date"] = "relevance"
    include_video_comment_counts: bool = True
    include_replies: bool = False
    max_replies_per_parent: int = Field(default=20, ge=1, le=1000)
    max_reply_pages_per_parent: int = Field(default=2, ge=1, le=10)
    max_total_reply_pages: int = Field(default=10, ge=1, le=50)
    classify_comments: bool = True
    exclude_irrelevant: bool = True


app = FastAPI(
    title="HarmLock API",
    description="Backend API for HarmLock Cyberbullying Detection System",
    version="1.1.0",
    lifespan=lifespan,
)

# Allow the local React/Vite frontend to send HTTP-only session cookies via CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept"],
    expose_headers=["Content-Disposition"],
)

# Register real authentication endpoints under /api/auth
app.include_router(auth_router)

# Register authenticated evidence and cybercrime report endpoints under /api
app.include_router(evidence_reports_router)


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
        backend_name = get_database_backend()
        if backend_name == "postgresql":
            db_name = db.execute(text("SELECT current_database()")).scalar_one()
            return {
                "status": "ok",
                "database": "connected",
                "backend": backend_name,
                "database_name": db_name,
            }
        db.execute(text("SELECT 1")).scalar_one()
        return {
            "status": "ok",
            "database": "connected",
            "backend": backend_name,
        }
    except (SQLAlchemyError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed. Check backend configuration and ensure the database is running.",
        ) from exc


@app.get("/api/ml/status")
def ml_model_status():
    """Report non-sensitive readiness metadata for the HarmLock ML classifier."""
    return get_predictor().get_status()


@app.post("/api/ml/predict", response_model=MLPredictResponse)
def predict_comment_severity(payload: MLPredictRequest):
    """Classify a single comment into Neither, Low, Moderate, or Severe (advisory)."""
    try:
        return get_predictor().predict(payload.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ModelLoadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during ML severity prediction.")
        raise HTTPException(
            status_code=500,
            detail="ML inference failed due to an unexpected server error."
        ) from exc


@app.post("/api/youtube/detect")
def detect_youtube_cyberbullying(payload: YouTubeDetectRequest):
    """Search YouTube videos, fetch comments (and optional replies), and classify with ML.

    Returns structured YouTube metadata, channel confirmation responses, raw
    comments enriched with advisory ML severity fields, per-video and overall
    severity summaries, and conservative quota estimates.

    The YouTube API key is read exclusively on the backend and is never
    accepted from or returned to clients.
    """
    try:
        return run_youtube_detection_with_ml(
            **payload.model_dump(),
            sort_by_severity=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except YouTubeConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during YouTube detection and ML classification.")
        raise HTTPException(
            status_code=500,
            detail="YouTube detection failed due to an unexpected server error.",
        ) from exc
