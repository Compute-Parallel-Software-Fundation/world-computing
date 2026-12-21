"""Contribution ponctuelle OpenCL par HTTPS sortant, sans écoute réseau."""

import argparse
import base64
import sys
import time
import zlib
from http.client import HTTPException
from pathlib import Path
from uuid import UUID

from cloud_agent import DEVICE, device
from cpu_worker import exchange

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gpu_pair import SIZE, prepare


def contribute(token: str, job: UUID, vendor: str) -> None:
    def send(command: dict[str, object]) -> dict[str, object]:
        for _ in range(3):
            reply = exchange(token, {"job": str(job), **command}, gpu=True)
            if reply.get("state") != "conflict":
                return reply
            time.sleep(0.4)
        raise ValueError("Tâche indisponible ou réservation expirée")

    reply = send({"action": "claim"})
    index, lease = reply.get("index"), reply.get("lease")
    if (
        reply.get("state") != "work"
        or type(index) is not int
        or index not in (0, 1)
        or not isinstance(lease, str)
        or str(UUID(lease)) != lease
    ):
        raise ValueError("Réservation GPU invalide")
    data = prepare(vendor, index)()
    if len(data) != SIZE:
        raise ValueError("Demi-matrice incomplète")
    encoded = base64.b64encode(zlib.compress(data)).decode("ascii")
    if len(encoded) > 8192:
        raise ValueError("Résultat GPU anormal")
    result = send({"action": "result", "lease": lease, "data": encoded})
    if result.get("state") != "accepted" or type(result.get("completed")) is not bool:
        raise ValueError("Résultat GPU non confirmé")
    print(
        "Matrice complète vérifiée"
        if result["completed"]
        else "Moitié vérifiée · autre moitié attendue"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=UUID, required=True)
    parser.add_argument("--vendor", choices=("intel", "nvidia"), required=True)
    parser.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    if not DEVICE.exists():
        raise SystemExit("Inscrire le PC avant de contribuer")
    try:
        contribute(device(), args.job, args.vendor)
    except (OSError, HTTPException, ValueError, RuntimeError) as error:
        raise SystemExit(f"Contribution GPU interrompue : {error}") from None
