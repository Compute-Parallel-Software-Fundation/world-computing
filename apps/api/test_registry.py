import os
import secrets
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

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


def test_desktop(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fastapi import FastAPI

    import desktop
    from main import admin

    app = FastAPI()
    desktop.enable_desktop(app, tmp_path, 58421)
    origin = "http://127.0.0.1:58421"
    browser = TestClient(app, base_url=origin)
    issue = "/api/v1/desktop/open"
    redeem = "/api/v1/desktop/session"
    operator = {"Authorization": f"Bearer {admin}"}
    assert browser.post(issue).status_code == 401
    code = browser.post(issue, headers=operator).json()
    headers = {"Origin": origin, "X-OCN-Code": code}
    assert (
        browser.post(
            redeem, headers={**headers, "Origin": "https://example.org"}
        ).status_code
        == 401
    )
    response = browser.post(redeem, headers=headers)
    assert response.json() == admin and response.headers["cache-control"] == "no-store"
    assert browser.post(redeem, headers=headers).status_code == 401
    headers["X-OCN-Code"] = browser.post(issue, headers=operator).json()
    now = time.monotonic()
    monkeypatch.setattr("desktop.time.monotonic", lambda: now + 61)
    assert browser.post(redeem, headers=headers).status_code == 401


def test_inference(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import inference

    path = "/api/v1/inference"
    headers = {"Authorization": "Bearer " + os.environ["OCN_ADMIN_TOKEN"]}
    body = {"prompt": "Bonjour"}
    catalog = "/api/v1/models/catalog"
    assert client.get(catalog).status_code == 401
    private = {"question": "privé", "reply": "secret"}
    refused = client.post(
        path + "/distributed",
        headers=headers,
        json={**body, "scope": "trusted", "history": [private]},
    )
    assert refused.status_code == 422 and "secret" not in refused.text
    monkeypatch.delenv("OCN_LLAMA_KEY", raising=False)
    assert client.get("/api/v1/models", headers=headers).json() == []
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers=headers).status_code == 503
    assert client.post(path + "/distributed", json=body).status_code == 401
    for unapproved in (body, {**body, "scope": "public"}, {**body, "scope": "local"}):
        response = client.post(path + "/distributed", json=unapproved, headers=headers)
        assert response.status_code == 422
        assert body["prompt"] not in response.text
    assert (
        client.post(
            path + "/distributed", json={**body, "scope": "trusted"}, headers=headers
        ).status_code
        == 503
    )
    assert client.get(path + "/agents", headers=headers).json() == []
    assert (
        client.post(
            path, json={**body, "distributed": True}, headers=headers
        ).status_code
        == 422
    )
    monkeypatch.setenv("OCN_LLAMA_KEY", secrets.token_hex(32))
    monkeypatch.setenv("OCN_MODEL_SHA256", "a" * 64)
    monkeypatch.setenv("OCN_MODEL_DEVICE", "CUDA0")
    monkeypatch.setenv("OCN_MODEL_BYTES", "1000")
    result = client.get(catalog, headers=headers)
    assert result.headers["cache-control"] == "no-store"
    assert result.json()[0]["digest"] == "a" * 64
    assert result.json()[0]["device"] == "CUDA0"
    for invalid in [
        {**body, "history": [private] * 5},
        {**body, "history": [{"role": "system", "content": "test"}]},
        {"prompt": "  "},
        {**body, "max_tokens": 257},
        {**body, "model": "autre"},
    ]:
        assert client.post(path, json=invalid, headers=headers).status_code == 422
    with inference.slot:
        assert client.post(path, json=body, headers=headers).status_code == 429


def test_monitoring(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from uuid import uuid4

    import main
    from database import Generation, Reading, engine
    from inference import Answer, Prompt
    from monitoring import cleanup

    def generate(_: Prompt) -> Answer:
        return Answer(
            text="réponse confidentielle",
            tokens=10,
            latency_ms=2500,
            tokens_per_second=4.0,
            truncated=False,
        )

    monkeypatch.setattr(main, "generate", generate)
    monkeypatch.setenv("OCN_MODEL_SHA256", "b" * 64)
    monkeypatch.setenv("OCN_MODEL_DEVICE", "CUDA0")
    headers = {"Authorization": "Bearer " + os.environ["OCN_ADMIN_TOKEN"]}
    path = "/api/v1/monitoring"
    assert client.get(path).status_code == 401
    assert client.get(path + "/history").status_code == 401
    assert (
        client.get(path + "/history?minutes=3000", headers=headers).status_code == 422
    )
    assert (
        client.post(
            "/api/v1/inference",
            headers=headers,
            json={"prompt": "question confidentielle"},
        ).status_code
        == 200
    )
    rates = "/api/v1/models/rates"
    assert client.get(rates).status_code == 401
    response = client.get(rates, headers=headers)
    assert response.headers["cache-control"] == "no-store"
    assert {
        "digest": "b" * 64,
        "device": "CUDA0",
        "samples": 1,
        "speed": 4.0,
    } in response.json()
    node = uuid4()
    now = datetime.now(UTC)
    expired = now - timedelta(hours=25)
    old = uuid4()
    interrupted = uuid4()
    with Session(engine) as db, db.begin():
        for at, power in [
            (expired, 100),
            (now - timedelta(minutes=5), 30),
            (now - timedelta(seconds=30), 20),
            (now - timedelta(seconds=10), 40),
        ]:
            db.add(Reading(recorded_at=at, node_id=node, cpu_percent=10, power_w=power))
        for identity, at in [(old, expired), (interrupted, now)]:
            db.add(
                Generation(
                    id=identity,
                    started_at=at,
                    state="running",
                    distributed=True,
                    agents=["a", "b"],
                )
            )
    cleanup(restart=True)
    with Session(engine) as db:
        assert db.get(Reading, (expired, node)) is None
        assert db.get(Generation, old) is None
    snapshot = client.get(path, headers=headers)
    assert "confidentielle" not in snapshot.text
    assert any(
        x["state"] == "interrupted" and x["agents"] == ["a", "b"]
        for x in snapshot.json()["tasks"]
    )
    history = client.get(path + "/history", headers=headers)
    assert history.status_code == 200
    assert history.json()["energy_wh"] == pytest.approx(30 * 20 / 3600)
    assert any(
        x["speed"] == 4 and x["latency"] == 2500 for x in history.json()["points"]
    )
    assert "confidentielle" not in history.text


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
    with Session(engine) as db, db.begin():
        db.query(Node).filter_by(name="alpha").delete()


def test_private_placement(client: TestClient) -> None:
    from uuid import uuid4

    from pydantic import ValidationError

    from collector import record
    from database import Node, engine
    from telemetry import Sample

    path = "/api/v1/scheduler/preview"
    admin = {"Authorization": "Bearer " + os.environ["OCN_ADMIN_TOKEN"]}
    request = {"backend": "nvidia", "ram_mib": 512, "vram_mib": 1024}
    assert client.post(path, json=request).status_code == 401
    sample = Sample(
        cpu="Test",
        cores=4,
        cpu_percent=10,
        ram_mib=8192,
        available_mib=4096,
        disk_free_mib=2048,
        latency_ms=15,
        gpu="GPU simulé",
        model_sha256="a" * 64,
        vram_total_mib=4096,
        vram_free_mib=1024,
    )
    with pytest.raises(ValidationError):
        Sample.model_validate({**sample.model_dump(), "vram_free_mib": 5000})
    ids = [uuid4() for _ in range(3)]
    try:
        assert (
            record("pc-a", ids[0], sample.model_copy(update={"zone": "FR"})) == b"OK\n"
        )
        assert record("pc-a", ids[0], sample) == b"BUSY\n"
        assert record("pc-a", ids[1], sample) == b"CONFLICT\n"
        assert (
            record("pc-b", ids[1], sample.model_copy(update={"latency_ms": 5}))
            == b"OK\n"
        )
        assert (
            record(
                "pc-c",
                ids[2],
                sample.model_copy(
                    update={
                        "latency_ms": 1,
                        "vram_free_mib": 100,
                        "model_sha256": "b" * 64,
                    }
                ),
            )
            == b"OK\n"
        )
        assert client.post(path, json=request, headers=admin).json()["name"] == "pc-b"
        assert (
            client.post(path, json={**request, "zone": "FR"}, headers=admin).json()[
                "name"
            ]
            == "pc-a"
        )
        assert (
            client.post(path, json={**request, "zone": "CH"}, headers=admin).status_code
            == 409
        )
        plan = "/api/v1/scheduler/replicas"
        batch = {**request, "vram_mib": 100, "replicas": 2, "model_sha256": "a" * 64}
        assert client.post(plan, json=batch).status_code == 401
        selected = client.post(plan, json=batch, headers=admin)
        assert selected.status_code == 200
        assert [n["name"] for n in selected.json()] == ["pc-b", "pc-a"]
        assert (
            client.post(plan, json={**batch, "replicas": 3}, headers=admin).status_code
            == 409
        )
        assert (
            client.post(
                plan, json={**batch, "model_sha256": "invalide"}, headers=admin
            ).status_code
            == 422
        )
        with Session(engine) as db, db.begin():
            db.query(Node).filter_by(id=ids[1]).update(
                {Node.last_seen: datetime.now(UTC) - timedelta(seconds=61)}
            )
        assert client.post(path, json=request, headers=admin).json()["name"] == "pc-a"
        assert client.post(plan, json=batch, headers=admin).status_code == 409
        assert (
            client.post(
                path, json={**request, "vram_mib": 1025}, headers=admin
            ).status_code
            == 409
        )
    finally:
        with Session(engine) as db, db.begin():
            db.query(Node).filter(Node.id.in_(ids)).delete()
