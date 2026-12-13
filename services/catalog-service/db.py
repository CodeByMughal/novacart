"""Database connection. The URL comes from an environment variable, never from code.

Local tests use SQLite; Docker Compose and Kubernetes pass a PostgreSQL URL like
postgresql+psycopg2://novacart:secret@postgres:5432/novacart
"""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./catalog.db")

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    # A small connection pool per pod; pool_pre_ping drops dead connections
    # (for example after the PostgreSQL pod restarts).
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=10)

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass
