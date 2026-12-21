import os
import secrets
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


@pytest.fixture(scope="module")
def client() -> TestClient:
    url = os.environ["OCN_TEST_URL"]
    if make_url(url).database != "ocn_test":
        pytest.fail("Utiliser une base jetable ocn_test")
    os.environ["DATABASE_URL"] = url
    os.environ["OCN_ADMIN_TOKEN"] = secrets.token_hex(32)
    from main import app

    return TestClient(app)


def test_registry(client: TestClient) -> None:
    from database import Node, engine

    path = "/api/v1/nodes"
    admin = {"Authorization": "Bearer " + os.environ["OCN_ADMIN_TOKEN"]}
    assert client.get("/api/v1/health").status_code == 200
    assert client.get(path).status_code == 401
    assert client.get(path, headers=admin).json() == []
    profile = {"name": "alpha", "gpu": "Test", "vram_total_mib": 8192}
    register = path + "/register"
    assert client.post(register, json=profile).status_code == 401
    assert (
        client.post(register, json={**profile, "extra": 1}, headers=admin).status_code
        == 422
    )
    first = client.post(register, json=profile, headers=admin)
    assert first.status_code == 201
    assert client.post(register, json=profile, headers=admin).status_code == 409
    assert not client.get(path, headers=admin).json()[0]["online"]
    key = {"Authorization": "Bearer " + first.json()["token"]}
    assert client.get(path, headers=key).status_code == 401
    for name in ["beta", "gamma", "delta"]:
        response = client.post(
            register, json={"name": name, "vram_total_mib": 0}, headers=admin
        )
        assert response.status_code == (409 if name == "delta" else 201)
    rows = client.get(path, headers=admin).json()
    assert len(rows) == 3 and "token_hash" not in rows[0] and "token" not in rows[0]
    beat = path + "/" + rows[0]["id"] + "/heartbeat"
    body = {"vram_free_mib": 4096}
    other = path + "/" + rows[1]["id"] + "/heartbeat"
    assert client.post(other, headers=key, json=body).status_code == 401
    assert client.post(beat, headers=admin, json=body).status_code == 401
    assert (
        client.post(beat, headers=key, json={"vram_free_mib": 8193}).status_code == 422
    )
    assert client.post(beat, headers=key, json=body).status_code == 204
    assert client.post(beat, headers=key, json=body).status_code == 429
    assert client.get(path, headers=admin).json()[0]["online"]
    with Session(engine) as db, db.begin():
        node = db.query(Node).filter_by(name="alpha").one()
        node.last_seen = datetime.now(UTC) - timedelta(seconds=60)
    assert not client.get(path, headers=admin).json()[0]["online"]
    with Session(engine) as db, db.begin():
        db.query(Node).update({Node.expires_at: datetime.now(UTC)})
    assert client.post(beat, headers=key, json=body).status_code == 401
    assert client.post(register, json=profile, headers=admin).status_code == 201
