# app/db.py
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.base import Base  # <- import Base, DO NOT re-declare

# -------------------------------------------------------------------
# Global SQLAlchemy Engine
# -------------------------------------------------------------------
engine = create_engine(
    settings.POSTGRES_URL,
    pool_pre_ping=True,
    echo=settings.SQL_ECHO,
)

# -------------------------------------------------------------------
# Shared sessionmaker for all DB access
# -------------------------------------------------------------------
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# -------------------------------------------------------------------
# Dependency for FastAPI routes
# -------------------------------------------------------------------
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
