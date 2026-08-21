import datetime
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy import Column, String, Float, Integer, DateTime
from src.core.config import DATABASE_URL, SYNC_DATABASE_URL

Base = declarative_base()

class Job(Base):
    __tablename__ = "jobs"
    id = Column(String, primary_key=True)
    text = Column(String, nullable=True)
    voice = Column(String, nullable=True)
    speed = Column(Float, nullable=True)
    status = Column(String, nullable=True)
    progress = Column(Integer, default=0)
    total_chars = Column(Integer, default=0)
    error_message = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

sync_engine = create_engine(SYNC_DATABASE_URL, echo=False)
sync_session = sessionmaker(sync_engine)

async def init_db() -> None:
    """Database initialization is now managed by Alembic."""
    pass

@asynccontextmanager
async def get_db():
    """Get an async context manager for the database session."""
    session = async_session()
    try:
        yield session
    finally:
        await session.close()
