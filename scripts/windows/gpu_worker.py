"""Contribution ponctuelle OpenCL par HTTPS sortant, sans écoute réseau."""

import argparse
import base64
import os
import sys
import threading
import time
import zlib
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from uuid import UUID

from cloud_agent import DEVICE, device
from cpu_worker import exchange

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gpu_pair import SIZE, compatible, engine, prepare
from gpu_probe import check_card, gpu_inventory


def contribute(token: str, job: UUID, vendor: str) -> None:
    deadline = time.monotonic() + 120

    def send(command: dict[str, object]) -> dict[str, object]:
        for _ in range(3):
            if time.monotonic() >= deadline:
                raise TimeoutError("Durée de contribution dépassée")
            reply = exchange(token, {"job": str(job), **command}, gpu=True)
            if reply.get("state") != "conflict":
                return reply
            time.sleep(0.4)
        raise ValueError("Tâche indisponible ou réservation expirée")

    if vendor == "auto":
        automatic(send)
        return
    reply = send({"action": "claim"})
    index, lease = reservation(reply, 2)
    data = prepare(vendor, index)()
    result = send({"action": "result", "lease": lease, "data": encode(data, SIZE)})
    print(
        "Matrice complète vérifiée"
        if accepted(result)
        else "Moitié vérifiée · autre moitié attendue"
    )


def reservation(reply: dict[str, object], lots: int) -> tuple[int, str]:
    index, lease = reply.get("index"), reply.get("lease")
    if (
        reply.get("state") != "work"
        or type(index) is not int
        or not 0 <= index < lots
        or not isinstance(lease, str)
        or str(UUID(lease)) != lease
    ):
        raise ValueError("Réservation GPU invalide")
    return index, lease


def encode(data: bytes, size: int) -> str:
    if len(data) != size:
        raise ValueError("Bloc incomplet")
    encoded = base64.b64encode(zlib.compress(data)).decode("ascii")
    if len(encoded) > 8192:
        raise ValueError("Résultat GPU anormal")
    return encoded


def accepted(result: dict[str, object]) -> bool:
    completed = result.get("completed")
    if result.get("state") != "accepted" or type(completed) is not bool:
        raise ValueError("Résultat GPU non confirmé")
    return completed


def automatic(send: Callable[[dict[str, object]], dict[str, object]]) -> None:
    runners = {}
    for name in ("nvidia", "intel"):
        if len(compatible(name)) != 1:
            print(f"{name} : carte absente ou sélection ambiguë")
            continue
        try:
            runners[name] = engine(name, 64)
        except RuntimeError as error:
            print(f"{name} indisponible : {error}")
    if not runners:
        raise RuntimeError("Aucun GPU compatible disponible")
    times = dict.fromkeys(runners, 0)
    counts = dict.fromkeys(runners, 0)
    previous: tuple[float, float] | None = None
    joules = 0.0
    measured = 0.0

    def sample() -> None:
        nonlocal previous, joules, measured
        watts = check_card(gpu_inventory())
        now = time.monotonic()
        if previous and 0 < now - previous[0] <= 45:
            seconds = now - previous[0]
            joules += seconds * (watts + previous[1]) / 2
            measured += seconds
        previous = now, watts

    while True:
        reply = send({"action": "next"})
        if reply.get("state") == "completed":
            break
        if reply.get("state") == "waiting":
            time.sleep(2)
            continue
        index, lease = reservation(reply, 8)
        while runners:
            # Equal cumulative kernel time gives faster GPUs proportionally more blocks.
            name = min(runners, key=times.__getitem__)
            try:
                if name == "nvidia":
                    sample()
                data, micros = runners[name](index)
                break
            except RuntimeError as error:
                print(f"{name} retiré : {error}")
                del runners[name]
        else:
            raise RuntimeError("Plus de GPU disponible, lot à réattribuer")
        times[name] += micros
        counts[name] += 1
        result = send(
            {
                "action": "block",
                "lease": lease,
                "data": encode(data, SIZE // 4),
                "accelerator": name,
                "kernelUs": micros,
            }
        )
        if accepted(result):
            break
    print("Matrice complète vérifiée")
    for name, count in counts.items():
        print(f"{name} : {count} lot(s), {times[name] / 1000:.3f} ms de noyau")
    if "nvidia" in runners and previous:
        try:
            sample()
        except RuntimeError as error:
            print(f"Mesure finale indisponible : {error}")
    if measured:
        print(
            f"NVIDIA entière sur {measured:.2f} s : ≈ {joules:.2f} J · {joules * 0.25 / 3600000:.8f} € à 0,25 €/kWh"
        )
    if counts.get("intel"):
        print("Intel : énergie non mesurée")


def expire() -> None:
    print("Arrêt après 120 s", file=sys.stderr, flush=True)
    os._exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=UUID, required=True)
    parser.add_argument("--vendor", choices=("intel", "nvidia", "auto"), required=True)
    parser.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    if not DEVICE.exists():
        raise SystemExit("Inscrire le PC avant de contribuer")
    timer = threading.Timer(120, expire)
    timer.daemon = True
    timer.start()
    try:
        contribute(device(), args.job, args.vendor)
    except (OSError, HTTPException, ValueError, RuntimeError) as error:
        raise SystemExit(f"Contribution GPU interrompue : {error}") from None
    finally:
        timer.cancel()
