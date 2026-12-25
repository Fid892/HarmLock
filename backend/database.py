import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Always load backend/.env regardless of the working directory
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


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


_configure_windows_libpq()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "harmlock_db")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

# Support a full DATABASE_URL if provided later; otherwise build safely via URL.create
# (URL.create automatically handles special characters in passwords).
DATABASE_URL = os.getenv("DATABASE_URL") or URL.create(
    drivername="postgresql+psycopg",
    username=DB_USER,
    password=DB_PASSWORD or None,
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME,
)

# SQLAlchemy engine configured for PostgreSQL using psycopg
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 5},
)

# Session factory for database interactions
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


# Base class for all SQLAlchemy ORM models
class Base(DeclarativeBase):
    pass


# FastAPI dependency that provides a database session per request
def get_db():
    if not os.getenv("DATABASE_URL") and not DB_PASSWORD:
        raise RuntimeError(
            "DB_PASSWORD is not set in backend/.env. "
            "Please add your PostgreSQL password to backend/.env."
        )

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
