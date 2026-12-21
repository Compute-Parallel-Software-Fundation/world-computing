"""Inventaire volontaire uniquement : aucun canal de commande ou de calcul."""

import argparse
import getpass
import hashlib
import json
import os
import time
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

from agent import measure, telemetry_tls


def submit(origin: str, token: str | None, code: str | None) -> str | None:
    url = urlsplit(origin)
    if (
        not url.hostname
        or url.username
        or url.password
        or origin != f"{url.scheme}://{url.netloc}"
    ):
        raise ValueError("Adresse du portail invalide")
    connection: HTTPConnection
    if url.scheme == "https":
        connection = HTTPSConnection(
            url.hostname, url.port, timeout=12, context=telemetry_tls()
        )
    elif url.scheme == "http" and url.hostname == "127.0.0.1":
        connection = HTTPConnection(url.hostname, url.port, timeout=12)
    else:
        raise ValueError("HTTPS obligatoire hors du poste local")
    sample = measure(inventory=True)
    del sample["disk_free_mib"]
    headers = {"Content-Type": "application/json"}
    if code:
        sample["code"] = code
    elif token:
        headers["Authorization"] = f"Bearer {token}"
    else:
        raise ValueError("Code d'association requis")
    try:
        connection.request(
            "POST",
            "/community/pair" if code else "/community/report",
            json.dumps(sample),
            headers,
        )
        response = connection.getresponse()
        if response.status != 200:
            raise SystemExit(
                f"Inventaire refusé ({response.status}). Vérifiez le code, le nom ou la révocation dans votre espace."
            )
        if not code:
            return None
        result = json.loads(response.read(4096))
        if not isinstance(result, dict) or not isinstance(result.get("token"), str):
            raise TypeError("Réponse du portail invalide")
        return str(result["token"])
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url")
    parser.add_argument("--pair", action="store_true")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    origin = (
        args.url
        or input("Adresse du portail [http://127.0.0.1:58422] : ").strip()
        or "http://127.0.0.1:58422"
    ).rstrip("/")
    folder = (
        Path(os.getenv("LOCALAPPDATA", str(Path.home() / ".local" / "share")))
        / "OCN"
        / "inventory"
    )
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = folder / (hashlib.sha256(origin.encode()).hexdigest() + ".device")
    print(
        f"Destination : {origin}\nPartage des mesures CPU, RAM et GPU. Aucun calcul. Ctrl+C pour arrêter."
    )
    if os.name == "nt":
        import win32crypt
    if file.exists() and not args.pair:
        raw = file.read_bytes()
        token = (
            win32crypt.CryptUnprotectData(raw, None, None, None, 1)[1]
            if os.name == "nt"
            else raw
        ).decode()
        submit(origin, token, None)
    else:
        code = getpass.getpass("Code temporaire de l'espace membre : ").strip()
        issued = submit(origin, None, code)
        if not issued:
            raise ValueError("Jeton absent")
        token = issued
        data = (
            win32crypt.CryptProtectData(token.encode(), "OCN", None, None, None, 1)
            if os.name == "nt"
            else token.encode()
        )
        with os.fdopen(
            os.open(file, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb"
        ) as stream:
            stream.write(data)
    print("Inventaire transmis. Laissez cette fenêtre ouverte pour le suivi.")
    while not args.once:
        time.sleep(15)
        submit(origin, token, None)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Suivi arrêté.")
