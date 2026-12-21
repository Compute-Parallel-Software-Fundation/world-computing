"""Portail local indépendant du coordinateur et de son profil."""

import argparse
import msvcrt
import os
import secrets
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import psycopg
import uvicorn
from launch import HOME, HOST, PG, ROOT, initialize, private_directory
from psycopg import sql

APP = ROOT / "apps" / "community"
STATE = HOME / "community"


def provision(state: Path, port: int, password: str) -> dict[str, str]:
    key = secrets.token_hex(32)
    with psycopg.connect(
        host=HOST,
        port=port,
        user="ocn_owner",
        password=password,
        dbname="postgres",
        autocommit=True,
        connect_timeout=5,
    ) as db:
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='registry'").fetchone():
            db.execute("CREATE ROLE registry LOGIN")
        db.execute(sql.SQL("ALTER ROLE registry PASSWORD {}").format(sql.Literal(key)))
        if not db.execute(
            "SELECT 1 FROM pg_database WHERE datname='community'"
        ).fetchone():
            db.execute("CREATE DATABASE community OWNER registry")
    return {
        **os.environ,
        "PGPASSWORD": key,
        "OCN_COMMUNITY_DSN": f"host={HOST} port={port} user=registry dbname=community",
        "OCN_COMMUNITY_ORIGIN": f"http://{HOST}:{58422 if state == STATE else 58423}",
    }


def run(state: Path, command: str) -> None:
    private_directory(state)
    port = 54874 if state == STATE else 54879
    stop = HOME / "community-demo.stop" if command == "demo" else state / "stop"
    with (state / "server.lock").open("a+b") as guard:
        msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
        stop.unlink(missing_ok=True)
        password = initialize(state)
        ctl: list[str | Path] = [PG / "pg_ctl.exe", "-D", state / "postgres", "-w"]
        subprocess.run(
            [*ctl, "-l", state / "postgres.log", "-o", f"-h {HOST} -p {port}", "start"],
            check=True,
        )
        try:
            env = provision(state, port, password)
            subprocess.run(
                [sys.executable, "community.py", "init"], cwd=APP, env=env, check=True
            )
            if command == "test":
                subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "test_community.py"],
                    cwd=APP,
                    env=env,
                    check=True,
                )
                return
            os.environ.update(env)
            if command == "start":
                sys.path.insert(0, str(ROOT / "apps" / "node-agent"))
                os.environ["OCN_LOCAL_MONITOR"] = "1"
            sys.path.insert(0, str(APP))
            server = uvicorn.Server(
                uvicorn.Config(
                    "community:app",
                    host=HOST,
                    port=58422 if state == STATE else 58423,
                    proxy_headers=False,
                    access_log=False,
                )
            )
            done = threading.Event()

            def watch() -> None:
                while not done.wait(0.5):
                    if (
                        stop.exists()
                        or not (state / "postgres" / "postmaster.pid").exists()
                    ):
                        server.should_exit = True
                        return

            threading.Thread(target=watch, daemon=True).start()
            try:
                server.run()
            finally:
                done.set()
        finally:
            subprocess.run([*ctl, "-m", "fast", "stop"], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["start", "stop", "admin", "test", "demo", "stop-demo"]
    )
    action = parser.parse_args().command
    if action in {"stop", "stop-demo"}:
        (STATE / "stop" if action == "stop" else HOME / "community-demo.stop").touch()
    elif action == "admin":
        if not (STATE / "postgres" / "postmaster.pid").exists():
            raise SystemExit("Démarrez le portail avant cette commande.")
        subprocess.run(
            [sys.executable, "community.py", "admin"],
            cwd=APP,
            check=True,
            env={
                **os.environ,
                "PGPASSWORD": initialize(STATE),
                "OCN_COMMUNITY_DSN": f"host={HOST} port=54874 user=ocn_owner dbname=community",
            },
        )
    elif action in {"test", "demo"}:
        with tempfile.TemporaryDirectory() as work:
            run(Path(work), action)
        if action == "demo":
            (HOME / "community-demo.stop").unlink(missing_ok=True)
    else:
        run(STATE, action)
