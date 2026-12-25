import os
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient

# Never bind tests to a developer's normal database or uploads.
_tmp = TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["TRACE_DATA_DIR"] = _tmp.name
os.environ["DATABASE_URL"] = os.environ.get(
    "TRACE_TEST_DATABASE_URL", "sqlite:///" + _tmp.name.replace(chr(92), "/") + "/tests.db"
)
os.environ["TRACE_TESTING"] = "1"
from app.core import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


@pytest.fixture
def client():
    with TestClient(app) as instance:
        yield instance


@pytest.fixture
def make_user():
    clients = []

    def create(handle="tester"):
        client = TestClient(app)
        clients.append(client)
        credentials = {"handle": handle, "password": "Trace-Test1234"}
        res = client.post("/api/v1/auth/register", json={**credentials, "display_name": handle})
        assert res.is_success, res.text
        if not client.cookies.get("trace_session"):
            assert client.post("/api/v1/auth/login", json=credentials).is_success
        return client

    yield create
    for instance in clients:
        instance.close()
