"""Télémétrie volontaire vers l'observatoire Azure, sans canal de commande."""

import argparse
import hashlib
import json
import logging
import msvcrt
import secrets
import sys
import threading
from http.client import HTTPException, HTTPSConnection
from typing import Any

import psycopg
import win32crypt
from launch import (
    DB_PORT,
    HOME,
    HOST,
    PILOT,
    ROOT,
    STATE,
    private_directory,
    tray_commands,
)

sys.path.insert(0, str(ROOT / "apps" / "node-agent"))
from agent import measure, telemetry_tls

DIRECTORY = HOME / "cloud-monitor"
DEVICE = DIRECTORY / "agent.dpapi"
STOP = DIRECTORY / "stop"
SITE = "icy-mud-0a447fc03.3.azurestaticapps.net"
logger = logging.getLogger("ocn.cloud")


def device(create: bool = False) -> str:
    if create and not DEVICE.exists():
        with DEVICE.open("xb") as stream:
            stream.write(
                win32crypt.CryptProtectData(
                    secrets.token_hex(32).encode(), "OCN Azure", None, None, None, 1
                )
            )
    return win32crypt.CryptUnprotectData(DEVICE.read_bytes(), None, None, None, 1)[
        1
    ].decode()


def inference() -> tuple[int | None, int | None, float | None]:
    if (
        not (STATE / "postgres" / "postmaster.pid").is_file()
        or not (STATE / "postgres.dpapi").is_file()
    ):
        logger.warning("Base privée arrêtée : statistiques indisponibles")
        return None, None, None
    with psycopg.connect(
        host=HOST,
        port=DB_PORT,
        dbname="ocn",
        user="ocn_owner",
        password=win32crypt.CryptUnprotectData(
            (STATE / "postgres.dpapi").read_bytes(), None, None, None, 1
        )[1].decode(),
        connect_timeout=3,
        options="-c default_transaction_read_only=on -c statement_timeout=3000",
    ) as db:
        row = db.execute("""SELECT coalesce(sum(tokens),0),count(tokens_per_second),avg(tokens_per_second)
            FROM public.generations WHERE state='completed' AND NOT distributed
            AND started_at>=now()-interval '24 hours'""").fetchone()
        if not row:
            raise RuntimeError("Agrégats absents")
        return int(row[0]), int(row[1]), float(row[2]) if row[2] is not None else None


def payload(
    sample: dict[str, Any], metrics: tuple[int | None, int | None, float | None]
) -> dict[str, object]:
    tokens, runs, speed = metrics
    return {
        "cpu": sample["cpu_percent"],
        "ram": sample["ram_mib"],
        "available": sample["available_mib"],
        "tokens": tokens,
        "runs": runs,
        "speed": speed,
        "cards": [
            {
                "total": c["total_mib"],
                "free": c["free_mib"],
                "load": c["usage_percent"],
                "temp": c["temperature_c"],
                "watts": c["power_w"],
            }
            for c in sample["cards"]
        ],
    }


def send(token: str, body: dict[str, object]) -> None:
    connection = HTTPSConnection(SITE, timeout=12, context=telemetry_tls())
    try:
        connection.request(
            "POST",
            "/api/network",
            json.dumps(body, allow_nan=False),
            {"Content-Type": "application/json", "X-OCN-Agent": token},
        )
        response = connection.getresponse()
        if response.status in {401, 403}:
            messages = {
                "pending": "En attente d’approbation · transmettre l’empreinte à l’administrateur OCN",
                "suspended": "Compte suspendu · réessayer après réactivation",
                "revoked": "PC révoqué · contacter l’administrateur OCN",
            }
            refused = "Accès refusé · contacter l’administrateur OCN"
            try:
                reason = json.loads(response.read(1024))
            except ValueError:
                raise SystemExit(refused) from None
            for code, message in messages.items():
                if reason == {"error": code}:
                    raise SystemExit(message)
            raise SystemExit(refused)
        if response.status == 422:
            raise SystemExit(f"Envoi refusé ({response.status})")
        if response.status != 200 or json.loads(response.read(1024)) != {
            "accepted": True
        }:
            raise HTTPException(f"Publication impossible ({response.status})")
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["invite", "check", "start", "tray", "once", "stop"]
    )
    parser.add_argument(
        "--tokens",
        action="store_true",
        help="Inclure les générations locales terminées sur 24 h",
    )
    args = parser.parse_args()
    if PILOT:
        if args.tokens:
            parser.error("Pilote limité aux mesures matérielles")
        if args.action in {"start", "tray", "once"}:
            consent = STATE / "cloud-consent.txt"
            if (
                not consent.is_file()
                or consent.read_text(encoding="utf-8-sig") != "hardware"
            ):
                parser.error("Partage désactivé : accord local requis")
    private_directory(DIRECTORY)
    if args.action == "invite":
        print(hashlib.sha256(device(create=True).encode()).hexdigest())
        return
    if args.action == "stop":
        STOP.touch()
        return
    if args.action == "check":
        print("Tokens, mesures, débit :", inference() if args.tokens else "désactivés")
        return
    tray = args.action == "tray"
    token = device(create=tray)
    with (DIRECTORY / "running.lock").open("wb") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise SystemExit(
                "Impossible de verrouiller la sonde, déjà active ?"
            ) from error
        quit_requested = threading.Event()
        if tray:
            threading.Thread(
                target=tray_commands,
                args=(quit_requested, threading.Event()),
                daemon=True,
            ).start()
        publish(token, args.tokens, args.action == "once", quit_requested, tray)


def publish(
    token: str,
    include_tokens: bool,
    once: bool,
    quit_requested: threading.Event,
    tray: bool,
) -> None:
    STOP.unlink(missing_ok=True)
    delay = 20
    while not STOP.exists() and not quit_requested.is_set():
        metrics: tuple[int | None, int | None, float | None] = (None, None, None)
        if include_tokens:
            try:
                metrics = inference()
            except psycopg.Error:
                logger.warning(
                    "Base locale indisponible : relevé sans statistiques d’inférence"
                )
        try:
            body = payload(measure(inventory=True), metrics)
            if quit_requested.is_set() or STOP.exists():
                break
            send(token, body)
            if tray:
                print(
                    "OCN_CLOUD_OK"
                    if not include_tokens or metrics[0] is not None
                    else "OCN_CLOUD_HARDWARE",
                    flush=True,
                )
            delay = 20
        except (OSError, HTTPException, json.JSONDecodeError) as error:
            if once:
                raise
            delay = min(300, delay * 2)
            if tray:
                print("OCN_CLOUD_RETRY", flush=True)
            logger.warning("Échec de publication : %s", error)
        if once:
            break
        for _ in range(delay):
            if STOP.exists() or quit_requested.wait(1):
                break


if __name__ == "__main__":
    main()
