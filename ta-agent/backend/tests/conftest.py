"""
Shared pytest fixtures for API integration tests.

Key insight: SQLite :memory: databases are per-connection. We use a
named in-memory URI with ?check_same_thread=false and StaticPool so
every session gets the SAME in-memory connection (and thus sees the
tables we created).
"""
import pytest
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker
from starlette.testclient import TestClient

from app.main import app
from app.db.models import Base
import app.db.session as db_session_mod


@pytest.fixture(scope="function")
def client():
    # StaticPool reuses the same underlying connection for all requests
    # so all sessions see the same in-memory state.
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def test_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    from app.db.session import get_db
    app.dependency_overrides[get_db] = test_get_db

    with patch.object(db_session_mod, "init_db", lambda: None):
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
