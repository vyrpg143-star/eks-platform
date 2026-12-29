import json

import boto3
import pytest
from sqlalchemy.exc import OperationalError

from app import init_db
from app.db import login_source, make_engine
from app.web import create_app


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db.create_table(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine):
    return create_app(engine).test_client()


def test_add_and_list_notes(client):
    assert client.post("/notes", json={"text": " first "}).json == {"id": 1, "text": "first"}
    client.post("/notes", json={"text": "second"})
    assert [n["text"] for n in client.get("/notes").json] == ["second", "first"]


@pytest.mark.parametrize("body", [{}, {"text": "  "}, {"text": 5}, {"text": "x" * 501}, ["text"], None])
def test_bad_note_is_rejected(client, body):
    assert client.post("/notes", json=body).status_code == 400
    assert client.get("/notes").json == []


def test_healthy_but_not_ready_without_database(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'missing' / 'x.db'}")
    client = create_app(engine).test_client()
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 503


def test_ready_with_database(client):
    assert client.get("/readyz").status_code == 200


def test_metrics_group_unknown_addresses(client):
    client.get("/notes")
    client.get("/random-1")
    client.get("/random-2")
    text = client.get("/metrics").text
    assert 'http_request_seconds_count{method="GET",route="/notes",status="200"} 1.0' in text
    assert 'route="unknown",status="404"} 2.0' in text
    assert "random" not in text


def test_creating_the_table_twice_is_safe(engine):
    init_db.create_table(engine)


def test_init_gives_up_after_its_attempts(monkeypatch, tmp_path):
    broken = make_engine(f"sqlite:///{tmp_path / 'missing' / 'x.db'}")
    monkeypatch.setattr(init_db, "make_engine", lambda: broken)
    assert init_db.main(attempts=2, wait=0) == 1


def test_password_is_read_again_after_rotation(monkeypatch):
    passwords = iter(["old", "new"])

    class FakeSecretsManager:
        def get_secret_value(self, SecretId):
            return {"SecretString": json.dumps({"username": "admin", "password": next(passwords)})}

    monkeypatch.setenv("DB_SECRET_ARN", "arn:aws:secretsmanager:us-east-1:123456789012:secret:x")
    monkeypatch.setattr(boto3, "client", lambda *a, **k: FakeSecretsManager())
    login = login_source()
    assert [login(), login()] == [("admin", "old"), ("admin", "new")]


def test_login_is_passed_to_mysql(monkeypatch):
    """Checks the real MySQL settings without a server."""
    import pymysql

    seen = {}

    def connect(**params):
        seen.update(params)
        raise pymysql.err.OperationalError(2003, "no server")

    monkeypatch.setattr(pymysql, "connect", connect)
    monkeypatch.delenv("DB_SECRET_ARN", raising=False)
    for name, value in {
        "DB_HOST": "mysql", "DB_NAME": "notes", "DB_USER": "u", "DB_PASSWORD": "p", "DB_SSL_CA": "/ca.pem",
    }.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(OperationalError):
        make_engine().connect()
    assert (seen["host"], seen["user"], seen["password"]) == ("mysql", "u", "p")
    assert seen["ssl"] == {"ca": "/ca.pem"}
