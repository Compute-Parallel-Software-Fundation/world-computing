#!/usr/bin/env python3
"""Client WCN Linux : partage volontaire au premier plan, un lot CPU par commande."""

import argparse
import getpass
import http.client
import json
import os
import re
import secrets
import stat
import sys
import time
from pathlib import Path

HOST = "xcskxczqvbpkureanrmc.supabase.co"
IDENTITY = Path.home() / ".local" / "share" / "wcn" / "device"


def rpc(method, token, **fields):
    if not re.fullmatch("[0-9a-f]{64}", token):
        raise ValueError("Code ou identité invalide.")
    key = Path(__file__).with_name("publishable.txt").read_text("ascii").strip()
    connection = http.client.HTTPSConnection(HOST, timeout=15)
    try:
        connection.request(
            "POST",
            "/rest/v1/rpc/" + method,
            json.dumps({"token": token, **fields}),
            {"Content-Type": "application/json", "apikey": key},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Service indisponible : HTTP {response.status}")
        return json.loads(response.read(1024))
    finally:
        connection.close()


def count_primes(batch):
    if batch not in range(4):
        raise ValueError("Lot CPU inconnu.")
    deadline = time.monotonic() + 10
    low = batch * 250000
    high = low + 250000
    composite = bytearray(250000)
    for divisor in range(2, 1000):
        if divisor * divisor >= high:
            break
        if divisor % 16 == 0:
            time.sleep(0.015)
            if time.monotonic() >= deadline:
                raise TimeoutError("Limite CPU de dix secondes atteinte.")
        first = max(divisor * divisor, low + (-low % divisor))
        if first < high:
            size = (high - 1 - first) // divisor + 1
            composite[first - low :: divisor] = b"\x01" * size
    return composite.count(0, max(0, 2 - low))


def one_batch(token):
    result = rpc("cpu_job", token, action="consent_one")
    if result == "empty":
        print("Aucun lot disponible.")
        return
    if result == "busy":
        raise RuntimeError("Un lot est déjà réservé pour ce poste.")
    if not isinstance(result, str) or not re.fullmatch(
        r"[0-3]:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", result
    ):
        raise RuntimeError("Réservation refusée. Vérifiez le partage et l’association.")
    batch, lease = result.split(":")
    try:
        answer = count_primes(int(batch))
    except (KeyboardInterrupt, TimeoutError):
        if rpc("cpu_job", token, action="cancel", lease=lease) != "cancelled":
            raise RuntimeError(
                "Annulation non confirmée. Le bail expire sous 60 s."
            ) from None
        raise
    if rpc("cpu_job", token, action="submit", lease=lease, answer=answer) != "verified":
        raise RuntimeError("Résultat non validé.")
    print(f"Lot {batch} vérifié : {answer} nombres premiers.")


def report(token, **fields):
    if rpc("windows_report", token, **fields) is not True:
        raise RuntimeError("Envoi refusé : code expiré ou appareil révoqué.")


def share(path):
    memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    if memory <= 0:
        raise RuntimeError("RAM indéterminée.")
    cores = len(os.sched_getaffinity(0))
    gib = max(1, memory // (1024**3))
    print(f"Partage public : {cores} CPU logiques, {gib} Gio RAM, aucun GPU partagé.")
    print(
        "Présence toutes les 5 minutes. Ctrl+C suspend les envois sans retirer les capacités."
    )
    if input("Confirmer le partage (oui) : ").strip().lower() != "oui":
        print("Partage annulé.")
        return
    fields = {"cores": cores, "memory_gib": gib, "cards": 0, "video_gib": 0}
    if path.exists():
        token = path.read_text("ascii")
        report(token, **fields)
    else:
        code = getpass.getpass("Code privé du portail : ").strip()
        token = secrets.token_hex(32)
        pending = path.with_suffix(".pending")
        if pending.exists():
            raise RuntimeError(
                "Association interrompue. Vérifiez le portail et le guide avant de réessayer."
            )
        with pending.open("x", encoding="ascii") as out:
            out.write(token)
        try:
            report(code, replacement=token, **fields)
        except (ValueError, RuntimeError):
            pending.unlink()
            raise
        pending.replace(path)
    print(
        "Partage actif. Pour un lot volontaire : ./wcn.py cpu dans un autre terminal."
    )
    while True:
        time.sleep(300)
        report(token, **fields)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["diagnostic", "share", "cpu", "withdraw"])
    action = parser.parse_args().action
    if action == "diagnostic":
        if [count_primes(i) for i in range(4)] != [22044, 19494, 18700, 18260]:
            raise RuntimeError("Échec du diagnostic CPU.")
        print("Diagnostic CPU hors ligne : 78 498 nombres premiers.")
        return
    if sys.platform != "linux" or os.geteuid() == 0 or not sys.stdin.isatty():
        raise RuntimeError("Utilisez un terminal Linux sans sudo.")
    os.umask(0o077)
    IDENTITY.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    for path in (IDENTITY.parent, IDENTITY):
        if path.is_symlink():
            raise RuntimeError("Identité : lien symbolique refusé.")
        if path.exists():
            info = path.stat()
            if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise RuntimeError(f"Permissions non privées : {path}")
    if action in ("share", "withdraw"):
        import fcntl

        with (IDENTITY.parent / "share.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError("Arrêtez le partage en cours avec Ctrl+C.") from None
            if action == "share":
                share(IDENTITY)
            else:
                if not IDENTITY.is_file():
                    raise RuntimeError("Aucune association locale.")
                report(IDENTITY.read_text("ascii"))
                print("Capacités retirées. L’association est conservée.")
        return
    if not IDENTITY.is_file():
        raise RuntimeError("Associez d’abord ce poste avec ./wcn.py share.")
    one_batch(IDENTITY.read_text("ascii"))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interruption. Les capacités déjà publiées restent déclarées.")
    except (
        OSError,
        ValueError,
        RuntimeError,
        http.client.HTTPException,
        EOFError,
    ) as exc:
        sys.exit(f"WCN : {exc}")
