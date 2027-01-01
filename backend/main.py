
import logging
from contextlib import asynccontextmanager
from typing import Dict, Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import Base, get_db, engine
import models  # noqa: F401 - register auth tables on Base.metadata
import search_models  # noqa: F401 - register search tables on Base.metadata
import monitoring_models  # noqa: F401 - register monitoring tables on Base.metadata
import notification_models  # noqa: F401 - register notification tables on Base.metadata
from auth_router import router as auth_router
from search_router import router as search_router
from monitoring_router import router as monitoring_router
from notification_router import router as notification_router
from ml_service.inference import ModelLoadError, get_predictor


logger = logging.getLogger(__name__)

SeverityLabel = Literal["Neither", "Low", "Moderate", "Severe"]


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


def init_database(target_engine=None) -> list[str]:
    """Create any missing tables in FK dependency order without modifying data.

    Uses SQLAlchemy Base.metadata.create_all(checkfirst=True), which is
    idempotent and preserves existing tables and rows. Note: this does NOT
    apply schema migrations (ALTER TABLE) to already-existing tables.
    """
    active_engine = engine if target_engine is None else target_engine
    table_names = sorted(Base.metadata.tables.keys())
    Base.metadata.create_all(bind=active_engine, checkfirst=True)
    return table_names


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        table_names = init_database(engine)
        logger.info(
            "Database initialization ready (%d tables verified: %s).",
            len(table_names),
            ", ".join(table_names),
        )
    except Exception as exc:
        logger.error(
            "Database initialization failed (%s).",
            type(exc).__name__,
        )
        raise

    yield


app = FastAPI(
    title="HarmLock API",
    description="Backend API for HarmLock Cyberbullying Detection System",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(auth_router)
app.include_router(search_router)
app.include_router(monitoring_router)
app.include_router(notification_router)

# Allow the React frontend to communicate with the backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {
        "message": "Welcome to HarmLock Backend"
    }

@app.get("/health")
def health_check():
    return {
        "status": "ok"
    }

@app.get("/health/db")
def database_health_check(db: Session = Depends(get_db)):
    try:
        db_name = db.execute(text("SELECT current_database()")).scalar_one()
        return {
            "status": "ok",
            "database": "connected",
            "database_name": db_name
        }
    except (SQLAlchemyError, RuntimeError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed. Check backend/.env settings and ensure PostgreSQL is running."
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
