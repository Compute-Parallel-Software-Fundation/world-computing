"""Registre communautaire indépendant des services privés de calcul."""

import argparse
import hashlib
import os
import secrets
import smtplib
import ssl
import subprocess
import time
from collections import deque
from collections.abc import Iterator
from email.message import EmailMessage
from http.client import HTTPConnection
from http.client import HTTPException as HTTPError
from importlib import import_module
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Annotated, Self
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import psycopg
import pycountry
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.conninfo import conninfo_to_dict
from psycopg.errors import UniqueViolation
from psycopg.rows import DictRow, dict_row
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, model_validator
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

HERE = Path(__file__).resolve().parent
PACKAGED = (HERE / "main.py").is_file()
SITE = HERE / "portal" if PACKAGED else HERE.parents[1] / "dist" / "portal"
WEB = HERE / "members" if PACKAGED else HERE.parent / "web" / "community-dist"
ORIGIN = os.getenv("OCN_COMMUNITY_ORIGIN", "http://127.0.0.1:58422")
address = urlsplit(ORIGIN)
if (
    not address.hostname
    or address.username
    or ORIGIN != f"{address.scheme}://{address.netloc}"
    or (
        address.scheme != "https"
        and not (address.scheme == "http" and address.hostname == "127.0.0.1")
    )
):
    raise RuntimeError("Origine HTTPS requise hors du poste local")
SECURE = address.scheme == "https"
LOCAL_MONITOR = (
    os.getenv("OCN_LOCAL_MONITOR") == "1"
    and ORIGIN == "http://127.0.0.1:58422"
    and not PACKAGED
)
SMTP_PORT = os.getenv("OCN_SMTP_PORT", "465")
if os.getenv("VERCEL") and not SECURE:
    raise RuntimeError("Origine HTTPS obligatoire sur Vercel")
if SECURE:
    if SMTP_PORT not in {"465", "587"}:
        raise RuntimeError("Port SMTP attendu : 465 ou 587")
    if not all(
        os.getenv(name)
        for name in (
            "OCN_SMTP_HOST",
            "OCN_SMTP_USER",
            "OCN_SMTP_PASSWORD",
            "OCN_SMTP_FROM",
        )
    ):
        raise RuntimeError("Configuration SMTP incomplète")
    if (
        conninfo_to_dict(os.environ["OCN_COMMUNITY_DSN"]).get("sslmode")
        != "verify-full"
    ):
        raise RuntimeError("PostgreSQL requiert sslmode=verify-full")
COOKIE = "__Host-ocn_member" if SECURE else f"ocn_member_{address.port}"
COOKIE_PATH = "/" if SECURE else "/community"
COUNTRIES = {country.alpha_2: country.numeric for country in pycountry.countries}
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[address.hostname])
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_hex(32))
slots = BoundedSemaphore(3)
lock = Lock()
attempts: dict[tuple[str, str], deque[float]] = {}


def limit(request: Request, category: str) -> None:
    if SECURE:
        client = request.client.host if request.client else "unknown"
        if os.getenv("VERCEL"):
            client = (
                request.headers.get("x-vercel-forwarded-for", client)
                .split(",")[0]
                .strip()
            )
        with connect() as db:
            db.execute("DELETE FROM request_limits WHERE until_at<=now()")
            row = db.execute(
                """INSERT INTO request_limits VALUES (%s,1,now()+interval '1 minute')
                ON CONFLICT(bucket) DO UPDATE SET hits=request_limits.hits+1 RETURNING hits""",
                (digest(category + ":" + client),),
            ).fetchone()
        if not row or row["hits"] > (3 if category == "mail" else 12):
            raise HTTPException(429, "Trop de tentatives. Réessayez dans une minute.")
        return
    now = time.monotonic()
    key = (request.client.host if request.client else "local", category)
    with lock:
        for old in list(attempts):
            if attempts[old][-1] <= now - 60:
                del attempts[old]
        recent = attempts.setdefault(key, deque())
        while recent and recent[0] <= now - 60:
            recent.popleft()
        if len(recent) >= 12:
            raise HTTPException(429, "Trop de tentatives. Réessayez dans une minute.")
        recent.append(now)


@app.middleware("http")
async def protect(request: Request, call_next: RequestResponseEndpoint) -> Response:
    if (
        (LOCAL_MONITOR or PACKAGED)
        and request.url.path.startswith("/community/")
        and request.url.path
        not in {"/community/stats", "/community/local", "/community/report"}
    ):
        return JSONResponse(
            {"detail": "Accès membre désactivé pendant le développement."}, 403
        )
    if request.method not in {"GET", "HEAD"}:
        if request.url.path not in {"/community/pair", "/community/report"} and (
            request.headers.get("origin") != ORIGIN
            or request.headers.get("x-ocn") != "member"
        ):
            return JSONResponse({"detail": "Origine refusée"}, 403)
        length = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "Longueur explicite requise"}, 411)
        if not length.isdecimal() or len(length) > 6 or int(length) > 65536:
            return JSONResponse({"detail": "Taille de requête invalide"}, 413)
    result = await call_next(request)
    result.headers["Cache-Control"] = "no-store"
    result.headers["X-Content-Type-Options"] = "nosniff"
    result.headers["Referrer-Policy"] = "no-referrer"
    result.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
    )
    return result


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, error: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        {"detail": "Informations invalides. Vérifiez les champs et leurs longueurs."},
        422,
    )


def connect() -> psycopg.Connection[DictRow]:
    return psycopg.connect(
        os.environ["OCN_COMMUNITY_DSN"],
        row_factory=dict_row,
        connect_timeout=5,
        prepare_threshold=None,
    )


def transaction() -> Iterator[psycopg.Connection[DictRow]]:
    with connect() as conn:
        yield conn


DB = Annotated[psycopg.Connection[DictRow], Depends(transaction, scope="function")]


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Recipient(Data):
    email: EmailStr


class Credentials(Recipient):
    password: SecretStr = Field(min_length=12, max_length=128)


class Profile(Data):
    handle: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,32}$")
    country: str | None = None

    @model_validator(mode="after")
    def country_code(self) -> Self:
        if self.country is not None and self.country not in COUNTRIES:
            raise ValueError("Pays invalide")
        return self


class Signup(Credentials, Profile):
    verification: SecretStr | None = Field(default=None, max_length=32)


def send_code(email: str, code: str) -> None:
    message = EmailMessage()
    message["From"] = os.environ["OCN_SMTP_FROM"]
    message["To"] = email
    message["Subject"] = "OpenCompute Network — Confirmez votre adresse"
    message.set_content(
        f"Code pour {ORIGIN} : {code}\nValable 10 minutes, à usage unique. Ne le communiquez à personne. Si vous n’avez rien demandé, ignorez ce message."
    )
    try:
        context = ssl.create_default_context()
        host = os.environ["OCN_SMTP_HOST"]
        transport = (
            smtplib.SMTP(host, 587, timeout=8)
            if SMTP_PORT == "587"
            else smtplib.SMTP_SSL(host, 465, context=context, timeout=8)
        )
        with transport as smtp:
            if SMTP_PORT == "587":
                smtp.starttls(context=context)
            smtp.login(os.environ["OCN_SMTP_USER"], os.environ["OCN_SMTP_PASSWORD"])
            smtp.send_message(message)
    except OSError:
        raise HTTPException(503, "Envoi impossible. Réessayez plus tard.") from None


@app.post("/community/verification")
def verification(data: Recipient, request: Request, db: DB) -> None:
    if not SECURE:
        raise HTTPException(404, "Vérification désactivée en local")
    limit(request, "mail")
    email = data.email.casefold()
    code = secrets.token_hex(8)
    db.execute("DELETE FROM email_codes WHERE sent_at<=now()-interval '10 minutes'")
    if not db.execute(
        """INSERT INTO email_codes(recipient,digest) VALUES (%s,%s)
        ON CONFLICT(recipient) DO UPDATE SET digest=excluded.digest,sent_at=now()
        WHERE email_codes.sent_at<=now()-interval '1 minute'""",
        (digest(email), digest(code)),
    ).rowcount:
        raise HTTPException(429, "Patientez une minute avant un nouvel envoi.")
    send_code(email, code)


def current_user(request: Request, db: DB) -> DictRow | None:
    if COOKIE not in request.cookies:
        return None
    return db.execute(
        """SELECT m.id,m.handle,m.email,m.country,m.admin FROM members m
        JOIN sessions s ON m.id=s.owner WHERE s.digest=%s AND s.expires_at>now()
        AND NOT m.suspended AND (NOT %s OR m.verified_at IS NOT NULL)""",
        (digest(request.cookies[COOKIE]), SECURE),
    ).fetchone()


def member(request: Request, db: DB) -> DictRow:
    row = current_user(request, db)
    if not row:
        raise HTTPException(401, "Connexion requise")
    return row


User = Annotated[DictRow, Depends(member)]


def admin(user: User) -> None:
    if not user["admin"]:
        raise HTTPException(403, "Droits insuffisants")


def session(
    db: psycopg.Connection[DictRow], response: Response, owner: UUID, request: Request
) -> None:
    token = secrets.token_urlsafe(32)
    db.execute(
        "DELETE FROM sessions WHERE expires_at<=now() OR digest=%s",
        (digest(request.cookies.get(COOKIE, "")),),
    )
    db.execute(
        "INSERT INTO sessions VALUES (%s,%s,now()+interval '12 hours')",
        (digest(token), owner),
    )
    response.set_cookie(
        COOKIE,
        token,
        path=COOKIE_PATH,
        httponly=True,
        secure=SECURE,
        samesite="strict",
        max_age=43200,
    )


@app.post("/community/signup", status_code=201)
def signup(data: Signup, db: DB, request: Request, response: Response) -> None:
    limit(request, "auth")
    if SECURE:
        code = (
            data.verification.get_secret_value().strip().lower()
            if data.verification
            else ""
        )
        if (
            not code
            or not db.execute(
                """DELETE FROM email_codes WHERE recipient=%s AND digest=%s
            AND sent_at>now()-interval '10 minutes'""",
                (digest(data.email.casefold()), digest(code)),
            ).rowcount
        ):
            raise HTTPException(400, "Code de vérification incorrect ou expiré.")
    owner = uuid4()
    with slots:
        password = hasher.hash(data.password.get_secret_value())
    try:
        db.execute(
            "INSERT INTO members (id,email,handle,password_hash,country,verified_at) VALUES (%s,%s,%s,%s,%s,CASE WHEN %s THEN now() END)",
            (owner, data.email.casefold(), data.handle, password, data.country, SECURE),
        )
    except UniqueViolation as error:
        raise HTTPException(409, "Adresse ou pseudonyme indisponible") from error
    session(db, response, owner, request)


@app.post("/community/login")
def login(data: Credentials, db: DB, request: Request, response: Response) -> None:
    limit(request, "auth")
    row = db.execute(
        "SELECT id,password_hash,suspended FROM members WHERE email=%s AND (NOT %s OR verified_at IS NOT NULL)",
        (data.email.casefold(), SECURE),
    ).fetchone()
    denied = HTTPException(401, "Identifiants incorrects ou compte indisponible")
    try:
        with slots:
            hasher.verify(
                row["password_hash"] if row else dummy, data.password.get_secret_value()
            )
    except VerifyMismatchError as error:
        raise denied from error
    if not row or row["suspended"]:
        raise denied
    session(db, response, row["id"], request)


@app.post("/community/logout")
def logout(db: DB, request: Request, response: Response) -> None:
    db.execute(
        "DELETE FROM sessions WHERE digest=%s",
        (digest(request.cookies.get(COOKIE, "")),),
    )
    response.delete_cookie(
        COOKIE, path=COOKIE_PATH, secure=SECURE, httponly=True, samesite="strict"
    )


@app.put("/community/profile")
def update(data: Profile, user: User, db: DB) -> None:
    try:
        db.execute(
            "UPDATE members SET handle=%s,country=%s WHERE id=%s",
            (data.handle, data.country, user["id"]),
        )
    except UniqueViolation as error:
        raise HTTPException(409, "Pseudonyme indisponible") from error


@app.get("/community/me")
def me(request: Request, db: DB) -> dict[str, object] | None:
    user = current_user(request, db)
    if user is None:
        return None
    machines = db.execute(
        """SELECT m.id,m.label,m.cpu,m.cores,m.ram_mib,m.available_mib,m.cpu_percent,m.last_seen,
        m.last_seen>now()-interval '60 seconds' AS online,
        COALESCE((SELECT json_agg(to_jsonb(c)-'machine' ORDER BY c.slot) FROM cards c WHERE c.machine=m.id),'[]') AS cards
        FROM machines m WHERE owner=%s ORDER BY m.label""",
        (user["id"],),
    ).fetchall()
    return {**user, "machines": machines}


class Pairing(Data):
    label: str = Field(pattern=r"^[\p{L}0-9][\p{L}0-9 ._-]{0,47}$")


@app.post("/community/codes")
def code(data: Pairing, user: User, db: DB) -> dict[str, str]:
    token = secrets.token_hex(12)
    db.execute(
        """INSERT INTO pairings VALUES (%s,%s,%s,now()+interval '5 minutes')
        ON CONFLICT(owner) DO UPDATE SET digest=excluded.digest,label=excluded.label,expires_at=excluded.expires_at""",
        (user["id"], digest(token), data.label),
    )
    return {"code": token}


class Card(Data):
    name: str = Field(min_length=1, max_length=160)
    total_mib: int = Field(ge=0, le=1048576)
    free_mib: int = Field(ge=0, le=1048576)
    usage_percent: int | None = Field(default=None, ge=0, le=100)
    temperature_c: int | None = Field(default=None, ge=-50, le=200)
    power_w: float | None = Field(default=None, ge=0, le=5000)


class Report(Data):
    cpu: str = Field(min_length=1, max_length=160)
    cores: int = Field(gt=0, le=65536)
    ram_mib: int = Field(gt=0, le=2**31 - 1)
    cpu_percent: float = Field(ge=0, le=100)
    available_mib: int = Field(ge=0, le=2**31 - 1)
    cards: list[Card] = Field(max_length=32)

    @model_validator(mode="after")
    def capacity(self) -> Self:
        if self.available_mib > self.ram_mib or any(
            c.free_mib > c.total_mib for c in self.cards
        ):
            raise ValueError("Capacité incohérente")
        return self


class Pair(Report):
    code: SecretStr = Field(min_length=24, max_length=24)


def store_cards(db: psycopg.Connection[DictRow], machine: UUID, data: Report) -> None:
    db.execute("DELETE FROM cards WHERE machine=%s", (machine,))
    for slot, card in enumerate(data.cards):
        db.execute(
            "INSERT INTO cards VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                machine,
                slot,
                card.name,
                card.total_mib,
                card.free_mib,
                card.usage_percent,
                card.temperature_c,
                card.power_w,
            ),
        )


@app.post("/community/pair")
def pair(data: Pair, db: DB, request: Request) -> dict[str, str]:
    limit(request, "pair")
    row = db.execute(
        """DELETE FROM pairings p USING members m WHERE p.digest=%s AND p.expires_at>now()
        AND m.id=p.owner AND NOT m.suspended AND (NOT %s OR m.verified_at IS NOT NULL)
        RETURNING p.owner,p.label""",
        (digest(data.code.get_secret_value()), SECURE),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Code invalide ou expiré")
    machine = uuid4()
    token = secrets.token_urlsafe(32)
    try:
        db.execute(
            """INSERT INTO machines (id,owner,label,digest,cpu,cores,ram_mib,cpu_percent,available_mib)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                machine,
                row["owner"],
                row["label"],
                digest(token),
                data.cpu,
                data.cores,
                data.ram_mib,
                data.cpu_percent,
                data.available_mib,
            ),
        )
    except UniqueViolation as error:
        raise HTTPException(409, "Nom déjà utilisé dans votre parc") from error
    store_cards(db, machine, data)
    return {"token": token}


@app.post("/community/report")
def report(data: Report, request: Request, db: DB) -> None:
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Jeton requis")
    row = db.execute(
        """UPDATE machines SET last_seen=now(),cpu=%s,cores=%s,ram_mib=%s,cpu_percent=%s,available_mib=%s
        FROM members m WHERE machines.owner=m.id AND NOT m.suspended AND digest=%s
        AND (NOT %s OR m.verified_at IS NOT NULL) RETURNING machines.id""",
        (
            data.cpu,
            data.cores,
            data.ram_mib,
            data.cpu_percent,
            data.available_mib,
            digest(auth[7:]),
            SECURE,
        ),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Machine révoquée ou suspendue")
    store_cards(db, row["id"], data)


@app.delete("/community/machines/{machine}")
def remove(machine: UUID, user: User, db: DB) -> None:
    if not db.execute(
        "DELETE FROM machines WHERE id=%s AND owner=%s", (machine, user["id"])
    ).rowcount:
        raise HTTPException(404, "Machine introuvable")


samples: deque[dict[str, object]] = deque(maxlen=720)


@app.get("/community/local")
def local_monitor(request: Request) -> dict[str, object]:
    if (
        not LOCAL_MONITOR
        or not request.client
        or request.client.host != "127.0.0.1"
        or request.headers.get("x-ocn") != "monitor"
    ):
        raise HTTPException(404, "Sonde non disponible")
    with lock:
        if samples and time.time() - float(str(samples[-1]["at"])) < 4:
            return {"points": list(samples)}
        try:
            measured = Report.model_validate(
                {
                    key: value
                    for key, value in import_module("agent")
                    .measure(inventory=True)
                    .items()
                    if key != "disk_free_mib"
                }
            )
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise HTTPException(503, "Mesure matérielle indisponible") from exc
        connection = HTTPConnection("127.0.0.1", 58421, timeout=1)
        try:
            connection.request("GET", "/api/v1/health")
            healthy = connection.getresponse().status == 200
        except (OSError, HTTPError):
            healthy = False
        finally:
            connection.close()
        samples.append(
            {
                "at": time.time(),
                "healthy": healthy,
                **measured.model_dump(exclude={"cards"}),
                "cards": [
                    {"slot": i, **card.model_dump()}
                    for i, card in enumerate(measured.cards)
                ],
            }
        )
        return {"points": list(samples)}


@app.get("/community/stats")
def stats(db: DB) -> dict[str, object]:
    totals = db.execute(
        """WITH eligible AS (
        SELECT id FROM members WHERE NOT suspended AND (NOT %s OR verified_at IS NOT NULL)
        ), fleet AS (
        SELECT m.id,m.owner,m.last_seen>now()-interval '60 seconds' AS online
        FROM machines m JOIN eligible u ON u.id=m.owner)
        SELECT (SELECT count(*) FROM eligible) AS members,
        count(DISTINCT f.id) AS machines,count(DISTINCT f.id) FILTER (WHERE online) AS online,
        count(c.slot) AS gpus,count(c.slot) FILTER (WHERE online) AS active_gpus,
        coalesce(sum(c.total_mib),0) AS installed_mib,
        coalesce(sum(c.total_mib) FILTER (WHERE online),0) AS total_mib,
        coalesce(sum(c.free_mib) FILTER (WHERE online),0) AS free_mib,
        sum(c.power_w) FILTER (WHERE online) AS watts,
        count(c.power_w) FILTER (WHERE online) AS power_samples
        FROM fleet f LEFT JOIN cards c ON f.id=c.machine""",
        (SECURE,),
    ).fetchone()
    assert totals is not None
    countries = db.execute(
        """SELECT u.country,count(DISTINCT u.id) AS owners,count(*) AS machines
        FROM members u JOIN machines m ON m.owner=u.id
        WHERE NOT u.suspended AND (NOT %s OR u.verified_at IS NOT NULL) AND u.country IS NOT NULL GROUP BY u.country
        ORDER BY owners DESC,u.country""",
        (SECURE,),
    ).fetchall()
    return {
        **totals,
        "countries": countries,
        "codes": COUNTRIES,
        "verification": SECURE,
        "local": LOCAL_MONITOR,
    }


@app.get("/community/admin", dependencies=[Depends(admin)])
def accounts(db: DB) -> list[DictRow]:
    return db.execute("""SELECT u.id,u.handle,u.admin,u.suspended,
        count(DISTINCT m.id) AS machines,
        count(DISTINCT m.id) FILTER (WHERE NOT u.suspended AND m.last_seen>now()-interval '60 seconds') AS online,
        count(c.slot) AS gpus, coalesce(sum(c.total_mib),0) AS installed_mib
        FROM members u LEFT JOIN machines m ON u.id=m.owner LEFT JOIN cards c ON c.machine=m.id
        GROUP BY u.id ORDER BY u.created_at DESC""").fetchall()


class Moderation(Data):
    suspended: bool


@app.put("/community/admin/{account}", dependencies=[Depends(admin)])
def moderate(account: UUID, data: Moderation, db: DB) -> None:
    if not db.execute(
        "UPDATE members SET suspended=%s WHERE id=%s AND NOT admin",
        (data.suspended, account),
    ).rowcount:
        raise HTTPException(404, "Compte modifiable introuvable")
    if data.suspended:
        db.execute("DELETE FROM sessions WHERE owner=%s", (account,))
        db.execute("DELETE FROM pairings WHERE owner=%s", (account,))


@app.get("/ready")
def ready(db: DB) -> dict[str, str]:
    db.execute("SELECT verified_at FROM members, email_codes, request_limits LIMIT 0")
    return {"status": "ok"}


@app.get("/")
def portal() -> HTMLResponse:
    html = (SITE / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(
        html.replace("<!-- community -->", '<a href="/membres/">Observatoire ↗</a>')
    )


@app.get("/membres/")
def explorer() -> FileResponse:
    return FileResponse(WEB / "community.html")


app.mount("/membres/assets", StaticFiles(directory=WEB / "assets", check_dir=False))
app.mount("/", StaticFiles(directory=SITE, check_dir=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init", "admin"])
    args = parser.parse_args()
    with connect() as connection:
        if args.command == "init":
            connection.execute((HERE / "schema.sql").read_text(encoding="utf-8"))
        else:
            email = input("Adresse du membre à promouvoir : ").strip().casefold()
            if not connection.execute(
                "UPDATE members SET admin=true WHERE email=%s AND NOT suspended",
                (email,),
            ).rowcount:
                raise SystemExit("Compte introuvable ou suspendu")
            print("Administrateur activé.")
