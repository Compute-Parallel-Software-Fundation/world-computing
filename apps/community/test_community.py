import os
import secrets
from unittest.mock import patch

import pytest
from community import COOKIE, ORIGIN, app, attempts, connect
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(
    os.getenv("OCN_COMMUNITY_DSN")
    != "host=127.0.0.1 port=54879 user=registry dbname=community",
    reason="Lancer community_server.py test sur le cluster jetable",
)
PASSWORD = secrets.token_urlsafe(24)
REPORT = {
    "cpu": "Test",
    "cores": 4,
    "ram_mib": 8192,
    "available_mib": 4096,
    "cpu_percent": 25,
    "cards": [
        {"name": "A", "total_mib": 2048, "free_mib": 1024},
        {"name": "B", "total_mib": 4096, "free_mib": 512, "power_w": 24},
    ],
}


@pytest.fixture(autouse=True)
def clean() -> None:
    attempts.clear()
    with connect() as db:
        db.execute("TRUNCATE members,email_codes,request_limits CASCADE")


def test_verified_signup(monkeypatch: pytest.MonkeyPatch) -> None:
    c = client()
    email = "mail@example.org"
    form = {"email": email, "handle": "mail", "password": PASSWORD}
    assert c.post("verification", json={"email": email}).status_code == 404
    monkeypatch.setattr("community.SECURE", True)
    assert c.post("signup", json=form).status_code == 400
    with patch("community.send_code") as send:
        assert c.post("verification", json={"email": email}).is_success
        code = send.call_args.args[1]
        assert c.post("verification", json={"email": email}).status_code == 429
        assert (
            c.post(
                "signup",
                json={**form, "verification": code, "email": "other@example.org"},
            ).status_code
            == 400
        )
        with connect() as db:
            db.execute("UPDATE email_codes SET sent_at=now()-interval '11 minutes'")
        assert c.post("signup", json={**form, "verification": code}).status_code == 400
        assert c.post("verification", json={"email": email}).is_success
        verified = {**form, "verification": send.call_args.args[1]}
        result = c.post("signup", json=verified)
        assert result.status_code == 201 and "Secure" in result.headers["set-cookie"]
        assert c.post("signup", json=verified).status_code == 400
        assert c.get("stats").json()["members"] == 1


def test_mail_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("community.SECURE", True)
    monkeypatch.setenv("OCN_SMTP_FROM", "test@example.org")
    monkeypatch.setenv("OCN_SMTP_HOST", "smtp.example.org")
    with patch("community.smtplib.SMTP_SSL", side_effect=OSError("private")):
        result = client().post("verification", json={"email": "mail@example.org"})
    assert result.status_code == 503 and "private" not in result.text
    with connect() as db:
        assert db.execute("SELECT 1 FROM email_codes").fetchone() is None


def test_relay_requires_starttls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("community.SECURE", True)
    monkeypatch.setattr("community.SMTP_PORT", "587")
    for field in ("HOST", "USER", "PASSWORD", "FROM"):
        monkeypatch.setenv("OCN_SMTP_" + field, "test@example.org")
    with patch("community.smtplib.SMTP") as relay:
        smtp = relay.return_value.__enter__.return_value
        smtp.starttls.side_effect = OSError("TLS unavailable")
        c = client()
        assert c.get(ORIGIN + "/ready").json() == {"status": "ok"}
        assert (
            c.post("verification", json={"email": "mail@example.org"}).status_code
            == 503
        )
        smtp.login.assert_not_called()
        smtp.send_message.assert_not_called()
        smtp.starttls.side_effect = None
        assert c.post("verification", json={"email": "mail@example.org"}).is_success
        assert [call[0] for call in smtp.method_calls] == [
            "starttls",
            "starttls",
            "login",
            "send_message",
        ]


def client() -> TestClient:
    return TestClient(
        app,
        base_url=ORIGIN + "/community/",
        headers={"Origin": ORIGIN, "X-OCN": "member"},
    )


def test_open_monitor_is_not_an_admin_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("community.LOCAL_MONITOR", True)
    c = client()
    assert c.get("stats").json()["local"] is True
    assert c.get("admin").status_code == 403
    assert c.post("signup", json={}).status_code == 403
    assert c.post("login", json={}).status_code == 403
    assert c.get("local", headers={"X-OCN": "monitor"}).status_code == 404
    assert c.post("report", json=REPORT).status_code == 401


def signup(name: str) -> TestClient:
    c = client()
    res = c.post(
        "signup",
        json={
            "handle": name,
            "email": name + "@example.org",
            "password": PASSWORD,
            "country": "FR",
        },
    )
    assert res.status_code == 201, res.text
    assert (
        "HttpOnly" in res.headers["set-cookie"]
        and "SameSite=strict" in res.headers["set-cookie"]
    )
    return c


def pair(c: TestClient, label: str) -> str:
    code = c.post("codes", json={"label": label}).json()["code"]
    res = c.post("pair", json={**REPORT, "code": code})
    assert res.status_code == 200, res.text
    assert c.post("pair", json={**REPORT, "code": code}).status_code == 401
    token = res.json()["token"]
    assert isinstance(token, str)
    return token


def test_sessions() -> None:
    c = signup("alpha")
    auth = {"email": "Alpha@example.org", "password": PASSWORD}
    assert c.get("admin").status_code == 403
    assert c.post("signup", json={**auth, "handle": "other"}).status_code == 409
    assert (
        c.post(
            "signup", json={**auth, "email": "another@example.org", "handle": "ALPHA"}
        ).status_code
        == 409
    )
    assert (
        c.post("logout", headers={"Origin": "https://example.org"}, json={}).status_code
        == 403
    )
    cookie = c.cookies[COOKIE]
    assert c.post("logout", json={}).is_success
    assert c.get("me", headers={"Cookie": f"{COOKIE}={cookie}"}).json() is None
    assert c.post("codes", json={"label": "PC"}).status_code == 401
    assert c.post("login", json={**auth, "password": PASSWORD + "x"}).status_code == 401
    assert c.post("login", json=auth).is_success
    assert c.get("me").json()["handle"] == "alpha"
    with connect() as db:
        row = db.execute("SELECT password_hash FROM members").fetchone()
        assert row and row["password_hash"].startswith("$argon2id$")
        db.execute("UPDATE sessions SET expires_at=now()")
    assert c.get("me").json() is None


def test_ownership_and_metrics() -> None:
    owner = signup("alpha")
    other = signup("beta")
    token = pair(owner, "Prive")
    headers = {"Authorization": "Bearer " + token}
    machine = owner.get("me").json()["machines"][0]
    assert len(machine["cards"]) == 2
    assert other.get("me").json()["machines"] == []
    url = "machines/" + machine["id"]
    assert other.delete(url).status_code == 404
    stats = client().get("stats")
    assert not any(x in stats.text for x in ("alpha", "Prive", "example.org", token))
    assert stats.json()["free_mib"] == 1536 and stats.json()["power_samples"] == 1
    with connect() as db:
        db.execute("UPDATE machines SET last_seen=now()-interval '61 seconds'")
    stale = client().get("stats").json()
    assert stale["online"] == stale["free_mib"] == 0 and stale["installed_mib"] == 6144
    assert stale["watts"] is None
    assert other.post("report", json=REPORT).status_code == 401
    assert (
        other.post(
            "report", headers=headers, json={**REPORT, "available_mib": 99999}
        ).status_code
        == 422
    )
    assert other.post(
        "report", headers=headers, json={**REPORT, "cards": []}
    ).is_success
    assert client().get("stats").json()["gpus"] == 0
    assert owner.delete(url).is_success
    assert other.post("report", headers=headers, json=REPORT).status_code == 401


def test_distinct_owners_and_suspension() -> None:
    a, b, c = map(signup, ("alpha", "beta", "gamma"))
    assert client().get("stats").json()["countries"] == []
    for i in range(3):
        pair(a, f"PC{i}")
    assert client().get("stats").json()["countries"] == [
        {"country": "FR", "owners": 1, "machines": 3}
    ]
    pair(b, "PC")
    pair(c, "PC")
    assert client().get("stats").json()["countries"] == [
        {"country": "FR", "owners": 3, "machines": 5}
    ]
    code = c.post("codes", json={"label": "New"}).json()["code"]
    with connect() as db:
        db.execute("UPDATE pairings SET expires_at=now()")
        db.execute("UPDATE members SET admin=true WHERE handle='alpha'")
    assert c.post("pair", json={**REPORT, "code": code}).status_code == 401
    url = "admin/" + c.get("me").json()["id"]
    rows = a.get("admin").json()
    fleet = next(row for row in rows if row["handle"] == "alpha")
    assert (
        fleet["machines"] == 3
        and fleet["gpus"] == 6
        and fleet["installed_mib"] == 18432
    )
    assert b.put(url, json={"suspended": True}).status_code == 403
    assert a.put(url, json={"suspended": True}).is_success
    assert c.get("me").json() is None
    assert client().get("stats").json()["countries"] == [
        {"country": "FR", "owners": 2, "machines": 4}
    ]
