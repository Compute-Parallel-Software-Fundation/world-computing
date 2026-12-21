"""Lanceur privé Windows : services locaux et participation mTLS facultative."""

import hashlib
import json
import msvcrt
import os
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import redirect_stdout
from datetime import UTC, datetime
from http.client import HTTPConnection
from pathlib import Path
from uuid import UUID

import psycopg
import win32api
import win32con
import win32crypt
import win32job
import win32security
from psycopg import sql
from station import Station, detect, identity, vulkan_pair

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
API = ROOT / "apps" / "api"
WEB = ROOT / "apps" / "web"
PG = HERE / "node_modules" / "@embedded-postgres" / "windows-x64" / "native" / "bin"
PILOT = (ROOT / "pilote.flag").is_file() or (ROOT / "OpenCompute-Pilote.exe").is_file()
PORTABLE = (ROOT / "portable.flag").is_file()
HOME = Path(os.environ["LOCALAPPDATA"]) / (
    "OCN-Pilote" if PILOT else "OCN-Portable" if PORTABLE else "OCN"
)
STATE = HOME / "desktop"
DATA = STATE / "postgres"
SERVER = HOME / "llama-b13562-cuda13" / "llama-server.exe"
MODEL = Path(os.environ.get("OCN_GGUF", r"D:\OCN\models\Qwen3-14B-Q5_K_M.gguf"))
HOST = "127.0.0.1"
PORT = 58421
DB_PORT = 54873
URL = f"http://{HOST}:{PORT}"
PYTHON = sys.executable
PROFILE = ROOT / "station.json"
NETWORK = STATE / "network"


def private_directory(state: Path = STATE) -> None:
    state.mkdir(parents=True, exist_ok=True)
    if state.is_junction() or state.is_symlink():
        raise RuntimeError("Le dossier de données ne doit pas être un lien.")
    user = win32security.GetTokenInformation(
        win32security.OpenProcessToken(
            win32api.GetCurrentProcess(), win32con.TOKEN_QUERY
        ),
        win32security.TokenUser,
    )[0]
    acl = win32security.ACL()
    acl.AddAccessAllowedAceEx(
        win32security.ACL_REVISION,
        win32con.OBJECT_INHERIT_ACE | win32con.CONTAINER_INHERIT_ACE,
        win32con.GENERIC_ALL,
        user,
    )
    win32security.SetNamedSecurityInfo(
        str(state),
        win32security.SE_FILE_OBJECT,
        win32security.DACL_SECURITY_INFORMATION
        | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        acl,
        None,
    )


def prepare() -> None:
    for port in (PORT, DB_PORT, 58081, 9443):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind((HOST, port))
            except OSError as error:
                raise RuntimeError(
                    f"Port local {port} indisponible. Aucun autre service n'a été arrêté."
                ) from error
    index = WEB / "dist" / "index.html"
    if not (WEB / "package.json").exists():
        for file in (index, PG / "initdb.exe", PG / "postgres.exe", PG / "pg_ctl.exe"):
            if not file.is_file():
                raise RuntimeError(
                    f"Installation incomplète : {file}. Réinstallez OCN."
                )
        return
    npm = shutil.which("npm.cmd")
    if not npm:
        raise RuntimeError("Node.js et npm sont requis.")
    for directory, binary in (
        (HERE, PG / "postgres.exe"),
        (WEB, WEB / "node_modules" / "vite" / "bin" / "vite.js"),
    ):
        lock = directory / "package-lock.json"
        installed = directory / "node_modules" / ".package-lock.json"
        if (
            not binary.exists()
            or not installed.exists()
            or lock.stat().st_mtime > installed.stat().st_mtime
        ):
            subprocess.run(
                [
                    npm,
                    "ci",
                    "--ignore-scripts",
                    "--prefer-offline",
                    "--no-audit",
                    "--no-fund",
                ],
                cwd=directory,
                stdin=subprocess.DEVNULL,
                check=True,
            )
    inputs = [
        WEB / name
        for name in (
            "index.html",
            "package-lock.json",
            "vite.config.mjs",
            "tsconfig.json",
        )
    ]
    inputs.extend((WEB / "src").rglob("*"))
    if not index.is_file() or any(
        path.stat().st_mtime > index.stat().st_mtime for path in inputs
    ):
        subprocess.run(
            [npm, "run", "build"], cwd=WEB, stdin=subprocess.DEVNULL, check=True
        )


def configure(role: str, host: str, model: str, zone: str = "") -> None:
    if PILOT and role != "observer":
        raise ValueError("Pilote limité à l’observatoire")
    profile = Station.model_validate(
        {"role": role, "host": host, "model": model or None, "zone": zone or None}
    )
    detect(ROOT, profile.model)
    if host:
        identity(
            NETWORK, "server" if role == "coordinator" else "agent", host, renew=True
        )
    PROFILE.with_suffix(".tmp").write_text(profile.model_dump_json(), encoding="utf-8")
    PROFILE.with_suffix(".tmp").replace(PROFILE)


def initialize(state: Path = STATE) -> str:
    data = state / "postgres"
    secret = state / "postgres.dpapi"
    if not secret.exists():
        if data.exists():
            raise RuntimeError(
                "Clé PostgreSQL manquante. Base existante laissée intacte."
            )
        secret.write_bytes(
            win32crypt.CryptProtectData(
                secrets.token_hex(32).encode(), "OCN", None, None, None, 1
            )
        )
    password = win32crypt.CryptUnprotectData(secret.read_bytes(), None, None, None, 1)[
        1
    ].decode()
    if not data.exists():
        with tempfile.TemporaryDirectory(dir=state) as work:
            pw = Path(work) / "initial"
            pw.write_text(password + "\n", encoding="ascii")
            cluster = Path(work) / "data"
            subprocess.run(
                [
                    PG / "initdb.exe",
                    "-D",
                    cluster,
                    "-U",
                    "ocn_owner",
                    "-A",
                    "scram-sha-256",
                    f"--pwfile={pw}",
                    "--locale=C",
                    "-E",
                    "UTF8",
                ],
                check=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
            )
            # Un lecteur Windows peut encore tenir un fichier après initdb.
            for attempt in range(11):
                try:
                    cluster.rename(data)
                    break
                except PermissionError:
                    if data.exists() or attempt == 10:
                        raise
                    time.sleep(0.25)
    return password


def migrate(password: str) -> dict[str, str]:
    app_password = secrets.token_hex(32)
    with psycopg.connect(
        host=HOST,
        port=DB_PORT,
        dbname="postgres",
        user="ocn_owner",
        password=password,
        autocommit=True,
        connect_timeout=5,
    ) as db:
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='ocn_api'").fetchone():
            db.execute("CREATE ROLE ocn_api LOGIN")
        db.execute(
            sql.SQL("ALTER ROLE ocn_api PASSWORD {}").format(sql.Literal(app_password))
        )
        if not db.execute("SELECT 1 FROM pg_database WHERE datname='ocn'").fetchone():
            db.execute("CREATE DATABASE ocn OWNER ocn_api")
    env = {
        **os.environ,
        "DATABASE_URL": f"postgresql+psycopg://ocn_api@{HOST}:{DB_PORT}/ocn",
        "PGPASSWORD": app_password,
    }
    subprocess.run(
        [PYTHON, "-m", "alembic", "upgrade", "head"],
        cwd=API,
        env=env,
        stdin=subprocess.DEVNULL,
        check=True,
    )
    return env


def request(path: str, token: str, method: str = "GET") -> object:
    client = HTTPConnection(HOST, PORT, timeout=5)
    try:
        client.request(
            method, "/api/v1/" + path, headers={"Authorization": f"Bearer {token}"}
        )
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Erreur HTTP {response.status} sur {path}")
        return json.loads(response.read())
    finally:
        client.close()


def open_dashboard(token: str) -> None:
    code = request("desktop/open", token, "POST")
    if not isinstance(code, str) or len(code) != 43:
        raise RuntimeError("Code de connexion invalide.")
    os.startfile(f"{URL}/#ocn={code}")


def tray_commands(quit_requested: threading.Event, reopen: threading.Event) -> None:
    try:
        while command := os.read(sys.stdin.fileno(), 1):
            if command == b"o":
                reopen.set()
            elif command == b"q":
                break
    finally:
        # Fermer la plateforme également si l'application Windows disparaît.
        quit_requested.set()


def run(tray: bool, dual: bool = False) -> None:
    stop = STATE / "stop"
    stop.unlink(missing_ok=True)
    quit_requested = threading.Event()
    reopen = threading.Event()
    if tray:
        threading.Thread(
            target=tray_commands, args=(quit_requested, reopen), daemon=True
        ).start()

    def stopping() -> bool:
        return quit_requested.is_set() or stop.exists()

    print("1/4  Vérification des composants du poste...")
    engine: tuple[Path, str] | None
    split = None
    if PILOT and (not (ROOT / "python").is_dir() or dual):
        raise ValueError("Configuration incompatible avec le pilote")
    if (ROOT / "python").is_dir():
        profile = Station.model_validate_json(PROFILE.read_bytes())
        if PILOT and profile.role != "observer":
            raise ValueError("Pilote limité à l’observatoire")
        if dual:
            if profile.role != "coordinator" or not profile.model:
                raise ValueError(
                    "Le partage Vulkan requiert un coordinateur avec modèle"
                )
            server, devices, split = vulkan_pair(ROOT, profile.model)
            engine = (server, devices)
        else:
            engine = detect(ROOT, profile.model) if profile.model else None
    else:
        profile = Station(role="coordinator", host="", model=MODEL)
        engine = (SERVER, "CUDA0")
    if profile.role == "observer":
        if not tray:
            raise SystemExit("Observatoire : utilisez OpenCompute.exe.")
        print("OCN_OBSERVER", flush=True)
        while not stopping():
            quit_requested.wait(0.25)
        return
    coordinator = profile.role == "coordinator"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    peers = []
    if profile.host:
        identity(NETWORK, "server" if coordinator else "agent", profile.host)
        if coordinator:
            peers = [
                alias
                for alias in ("beta", "gamma")
                if (NETWORK / f"{alias}.crt").is_file()
            ]
            if not peers:
                raise RuntimeError(
                    f"Appairage requis : ajouter beta.crt ou gamma.crt dans {NETWORK}"
                )
        elif not (NETWORK / "server.crt").is_file():
            raise RuntimeError(f"Appairage requis : ajouter server.crt dans {NETWORK}")
    if coordinator:
        prepare()
        for name in ("agent", "server"):
            identity(STATE, name, HOST, renew=True)
    llama: list[str | Path] = [PYTHON, "local_llama.py"]
    if engine and profile.model:
        llama.extend(
            ["--server", engine[0], "--device", engine[1], "--model", profile.model]
        )
        if split:
            llama.extend(["--layer-split", split])
    if stopping():
        return
    # Les stubs pywin32 312 indiquent None au lieu du PyHANDLE Windows.
    job: int = win32job.CreateJobObject(None, "OCN-" + secrets.token_hex(16))  # type: ignore[func-returns-value,assignment]
    limits = win32job.QueryInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation
    )
    limits["BasicLimitInformation"]["LimitFlags"] |= (
        win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    )
    win32job.SetInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation, limits
    )
    children: dict[str, subprocess.Popen[bytes]] = {}

    def start(
        name: str, command: list[str | Path], env: dict[str, str] | None = None
    ) -> None:
        child = subprocess.Popen(
            command,
            cwd=API,
            env=env,
            stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        children[name] = child
        handle = win32api.OpenProcess(
            win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, child.pid
        )
        try:
            win32job.AssignProcessToJobObject(job, handle)
        finally:
            win32api.CloseHandle(handle)

    def check() -> None:
        for name, child in children.items():
            if child.poll() is not None:
                raise RuntimeError(
                    f"Arrêt inattendu : {name} (code {child.returncode})."
                )

    try:
        if not coordinator:
            agent: list[str | Path] = [
                PYTHON,
                ROOT / "apps" / "node-agent" / "agent.py",
                "--host",
                profile.host,
                "--folder",
                NETWORK,
            ]
            if profile.zone:
                agent.extend(["--zone", profile.zone])
            if profile.role == "worker" and profile.model:
                agent.extend(["--model", profile.model])
                start("Calcul", [*llama, "--join", profile.host, "--folder", NETWORK])
            start("Sonde", agent)
            print("OCN_WORKER" if profile.role == "worker" else "OCN_AGENT", flush=True)
            print("Participation activée. Arrêt : Q ou menu OCN.")
            while not stopping():
                check()
                if (
                    not tray
                    and sys.stdin.isatty()
                    and msvcrt.kbhit()
                    and msvcrt.getwch().lower() == "q"
                ):
                    break
                time.sleep(0.25)
            return
        print("2/4  Préparation de PostgreSQL et des migrations...")
        owner = initialize()
        start(
            "PostgreSQL",
            [PG / "postgres.exe", "-D", DATA, "-h", HOST, "-p", str(DB_PORT)],
        )
        for _ in range(120):
            check()
            try:
                with psycopg.connect(
                    host=HOST,
                    port=DB_PORT,
                    dbname="postgres",
                    user="ocn_owner",
                    password=owner,
                    connect_timeout=2,
                ):
                    break
            except psycopg.OperationalError:
                time.sleep(0.25)
        else:
            raise RuntimeError("PostgreSQL n'est pas prêt.")
        env = migrate(owner)
        if stopping():
            return
        cert = ssl.PEM_cert_to_DER_cert(
            (STATE / "agent.crt").read_text(encoding="ascii")
        )
        node_id = UUID(bytes=hashlib.sha256(cert).digest()[:16])
        # Le registre conserve l'ancien alias cinq minutes après une rotation.
        with psycopg.connect(
            host=HOST,
            port=DB_PORT,
            dbname="ocn",
            user="ocn_api",
            password=env["PGPASSWORD"],
        ) as db:
            db.execute(
                "DELETE FROM nodes WHERE name='agent' AND id<>%s AND telemetry IS NOT NULL",
                (node_id,),
            )
        started = datetime.now(UTC)
        print("3/4  Démarrage de la sonde privée et du modèle...")
        start("Collecteur", [PYTHON, "collector.py", HOST, STATE, "agent"], env)
        if peers:
            start(
                "Collecteur réseau",
                [PYTHON, "collector.py", profile.host, NETWORK, *peers],
                env,
            )
            llama.extend(
                ["--coordinate", profile.host, "--folder", NETWORK, "--peers", *peers]
            )
        token = secrets.token_hex(32)
        start(
            "API",
            [*llama, "--desktop", "--port", str(PORT)],
            {**env, "OCN_ADMIN_TOKEN": token},
        )
        start(
            "Sonde",
            [
                PYTHON,
                ROOT / "apps" / "node-agent" / "agent.py",
                "--host",
                HOST,
                "--folder",
                STATE,
            ],
        )
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            check()
            if stopping():
                return
            try:
                if request("health", token) == {"status": "ok"} and request(
                    "models", token
                ):
                    nodes = request("nodes", token)
                    if isinstance(nodes, list) and any(
                        n["id"] == str(node_id)
                        and n["online"]
                        and n["telemetry"]
                        and datetime.fromisoformat(n["last_seen"]) >= started
                        for n in nodes
                    ):
                        break
            except ConnectionRefusedError:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError(
                "Délai de démarrage dépassé : vérifier l'API et la sonde."
            )
        print("4/4  OCN est prêt. Ouverture du tableau de bord.")
        open_dashboard(token)
        if tray:
            print("OCN_READY", flush=True)
        else:
            print(
                "Gardez cette fenêtre ouverte. [O] Rouvrir le tableau de bord   [Q] Arrêter OCN"
            )
        while not stopping():
            check()
            if reopen.is_set():
                reopen.clear()
                open_dashboard(token)
            if not tray and sys.stdin.isatty() and msvcrt.kbhit():
                action = msvcrt.getwch().lower()
                if action == "q":
                    break
                if action == "o":
                    open_dashboard(token)
            time.sleep(0.25)
    finally:
        if tray:
            print("OCN_STOPPING", flush=True)
        print("Arrêt des services OCN...")
        try:
            for name, child in reversed(children.items()):
                if child.poll() is None:
                    if name == "PostgreSQL":
                        subprocess.run(
                            [PG / "pg_ctl.exe", "-D", DATA, "-m", "fast", "-w", "stop"],
                            check=True,
                            stdin=subprocess.DEVNULL,
                            timeout=70,
                        )
                    else:
                        child.terminate()
                    child.wait(timeout=10)
        finally:
            win32api.CloseHandle(job)
            stop.unlink(missing_ok=True)


def main() -> None:
    win32api.SetErrorMode(  # type: ignore[no-untyped-call]
        win32con.SEM_FAILCRITICALERRORS | win32con.SEM_NOOPENFILEERRORBOX
    )
    private_directory()
    with (STATE / "launch.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SystemExit(
                "OCN est déjà lancé. Utilisez son icône ou la console existante."
            ) from None
        if sys.argv[1:2] == ["--configure"]:
            with (
                (ROOT / "detection.txt").open("w", encoding="utf-8") as report,
                redirect_stdout(report),
            ):
                try:
                    configure(*sys.argv[2:])
                except (ValueError, RuntimeError, OSError) as error:
                    print(error)
                    raise
        else:
            run("--tray" in sys.argv[1:], "--dual" in sys.argv[1:])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Lancement annulé.")
