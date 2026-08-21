import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import create_engine

from src.main import app
from src.core.db import Base
from src.core import db


@pytest.fixture(autouse=True)
async def setup_test_db(monkeypatch, tmp_path):
    """Fixture to use a temporary SQLite DB for tests without polluting local state."""
    db_url = f"sqlite+aiosqlite:///{tmp_path}/test.db"
    
    test_engine = create_async_engine(db_url, echo=False)
    test_async_session = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)
    
    monkeypatch.setattr(db, "engine", test_engine)
    monkeypatch.setattr(db, "async_session", test_async_session)

    sync_url = f"sqlite:///{tmp_path}/test.db"
    sync_test_engine = create_engine(sync_url)
    Base.metadata.create_all(sync_test_engine)

@pytest.fixture
async def async_client():
    """Fixture for an async HTTPX client to test FastAPI endpoints."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
