"""Calcul CPU volontaire : quatre intervalles fixes, sans code distant."""

import argparse
import json
import threading
from http.client import HTTPException, HTTPSConnection
from math import isqrt
from uuid import UUID

from cloud_agent import DEVICE, SITE, device, telemetry_tls, tray_commands


def count_primes(index: int) -> int:
    if type(index) is not int or not 0 <= index < 4:
        raise ValueError("Lot CPU inconnu")
    start = index * 250_000
    end = start + 250_000
    flags = bytearray(b"\x01") * 250_000
    if start == 0:
        flags[:2] = b"\x00\x00"
    for divisor in range(2, isqrt(end - 1) + 1):
        first = max(divisor**2, start + (-start % divisor))
        if first < end:
            flags[first - start :: divisor] = bytes(1 + (end - 1 - first) // divisor)
    return sum(flags)


def exchange(
    token: str, command: dict[str, object], *, gpu: bool = False
) -> dict[str, object]:
    kind = "GPU" if gpu else "CPU"
    connection = HTTPSConnection(SITE, timeout=10, context=telemetry_tls())
    try:
        connection.request(
            "POST",
            "/api/gpu" if gpu else "/api/cpu",
            json.dumps(command),
            {"Content-Type": "application/json", "X-OCN-Agent": token},
        )
        response = connection.getresponse()
        if response.status in (401, 403):
            raise SystemExit(f"PC non autorisé pour le calcul {kind}")
        if response.status == 409:
            return {"state": "conflict"}
        if response.status != 200:
            raise HTTPException(f"HTTP {response.status}")
        reply = json.loads(response.read(1024))
        if not isinstance(reply, dict):
            raise HTTPException(f"Réponse {kind} invalide")
        return reply
    finally:
        connection.close()


def contribute(token: str, stop: threading.Event, job: str | None = None) -> None:
    claim: dict[str, object] = {"action": "claim"}
    if job is not None:
        claim["job"] = str(UUID(job))
    while not stop.is_set():
        reply = exchange(token, claim)
        state = reply.get("state")
        delay = 15
        if state == "work":
            index, lease = reply.get("index"), reply.get("lease")
            if (
                not isinstance(index, int)
                or not isinstance(lease, str)
                or str(UUID(lease)) != lease
            ):
                raise ValueError("Lot CPU invalide")
            if stop.is_set():
                break
            count = count_primes(index)
            for _ in range(3):
                if stop.is_set():
                    return
                result = exchange(
                    token, {"action": "result", "lease": lease, "count": count}
                )
                state = result.get("state")
                if state == "accepted":
                    wait = result.get("delay", 3)
                    if type(wait) is not int or not 1 <= wait <= 3:
                        raise ValueError("Délai de contribution invalide")
                    delay = wait
                    if job and result.get("completed") is True:
                        print("Tâche vérifiée · arrêt du test", flush=True)
                        return
                if state != "conflict" or stop.wait(0.5):
                    break
        labels = {
            "idle": "En attente de lots",
            "paused": "Pause administrateur",
            "conflict": "Lot expiré ou réattribué",
            "accepted": "Lot vérifié · contribution active",
        }
        if not isinstance(state, str) or state not in labels:
            raise ValueError("Statut CPU invalide")
        print(labels[state], flush=True)
        stop.wait(delay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--job", type=UUID, help="Limiter le test à une tâche CPU pendant 120 s maximum"
    )
    args = parser.parse_args()
    if not DEVICE.exists():
        raise SystemExit("Inscrire le PC avant de contribuer")
    stopped = threading.Event()
    if args.job:
        timeout = threading.Timer(120, stopped.set)
        timeout.daemon = True
        timeout.start()
    else:
        threading.Thread(
            target=tray_commands, args=(stopped, threading.Event()), daemon=True
        ).start()
    try:
        contribute(device(), stopped, str(args.job) if args.job else None)
    except (OSError, HTTPException, ValueError) as error:
        raise SystemExit(
            f"Communication CPU interrompue ({type(error).__name__})"
        ) from None
