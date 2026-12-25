
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import get_db

app = FastAPI(
    title="HarmLock API",
    description="Backend API for HarmLock Cyberbullying Detection System",
    version="1.0.0"
)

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
