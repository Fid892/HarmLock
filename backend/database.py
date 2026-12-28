import os
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# Always load backend/.env regardless of the working directory
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_SQLITE_PATH = BASE_DIR / "harmlock.db"


def _configure_windows_libpq() -> None:
    """Use the official signed PostgreSQL libpq.dll on Windows when available.

    This avoids failures when Windows Application Control blocks the bundled
    psycopg-binary DLL.
    """
    if os.name != "nt":
        return

    pg_bin_candidates: list[Path] = []
    custom_bin = os.getenv("PG_BIN_DIR")
    if custom_bin:
        pg_bin_candidates.append(Path(custom_bin))

    pg_root = Path(r"C:\Program Files\PostgreSQL")
    if pg_root.exists():
        versions = sorted(
            (p / "bin" for p in pg_root.iterdir() if p.is_dir()),
            key=lambda p: int(p.parent.name) if p.parent.name.isdigit() else 0,
            reverse=True,
        )
        pg_bin_candidates.extend(versions)

    for bin_dir in pg_bin_candidates:
        if (bin_dir / "libpq.dll").is_file():
            bin_str = str(bin_dir)
            current_path = os.environ.get("PATH", "")
            if bin_str.lower() not in current_path.lower().split(os.pathsep):
                os.environ["PATH"] = f"{bin_str}{os.pathsep}{current_path}"
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(bin_str)
            os.environ.setdefault("PSYCOPG_IMPL", "python")
            break


def _build_database_url() -> tuple[str | URL, str]:
    """Resolve database connection string.

    Priority:
    1. Explicit DATABASE_URL env var (supports SQLite or PostgreSQL).
    2. PostgreSQL via DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD when DB_PASSWORD is set.
    3. Local persistent SQLite file (backend/harmlock.db) for zero-setup development.
    """
    explicit_url = os.getenv("DATABASE_URL", "").strip()
    if explicit_url:
        backend_name = "sqlite" if explicit_url.startswith("sqlite") else "postgresql"
        if backend_name == "postgresql":
            _configure_windows_libpq()
        return explicit_url, backend_name

    db_password = os.getenv("DB_PASSWORD", "").strip()
    if db_password:
        _configure_windows_libpq()
        url = URL.create(
            drivername="postgresql+psycopg",
            username=os.getenv("DB_USER", "postgres"),
            password=db_password,
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "5432")),
            database=os.getenv("DB_NAME", "harmlock_db"),
        )
        return url, "postgresql"

    sqlite_url = f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"
    return sqlite_url, "sqlite"


DATABASE_URL, DATABASE_BACKEND = _build_database_url()

_engine_kwargs: dict = {"pool_pre_ping": True}
if DATABASE_BACKEND == "sqlite":
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    _engine_kwargs["connect_args"] = {"connect_timeout": 5}

# SQLAlchemy engine configured for PostgreSQL (via psycopg) or local SQLite fallback
engine = create_engine(DATABASE_URL, **_engine_kwargs)

# Enforce foreign key constraints (and cascade deletes) on SQLite connections
if DATABASE_BACKEND == "sqlite":
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

# Session factory for database interactions
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def get_database_backend() -> str:
    return DATABASE_BACKEND


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
