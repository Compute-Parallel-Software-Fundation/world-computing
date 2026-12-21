"""Contribution ponctuelle OpenCL par HTTPS sortant, sans écoute réseau."""

import argparse
import base64
import hashlib
import os
import subprocess
import sys
import threading
import time
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from statistics import median
from uuid import UUID

import psutil
import win32api
from cloud_agent import DEVICE, device
from cpu_worker import exchange
from gpu_session import availability, in_window

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gpu_pair import SIZE, compatible, engine, prepare
from gpu_probe import check_card, gpu_inventory

Runner = Callable[[int], tuple[bytes, int]]
Block = tuple[int, str, bytes, int]


class IdleGate:
    def __init__(self, start: int, end: int):
        if not (0 <= start < 24 and 0 <= end < 24 and start != end):
            raise ValueError("Plage horaire invalide")
        self.policy = argparse.Namespace(
            start=start, end=end, idle=1, reserve=4, temp=70, power=60
        )
        self.last_input: int | None = None

    def check_input(self) -> int:
        hour = datetime.now().hour
        if not in_window(hour, self.policy):
            raise RuntimeError("Hors plage horaire")
        last = win32api.GetLastInputInfo()
        elapsed = (win32api.GetTickCount() - last) & 0xFFFFFFFF
        if self.last_input is not None and (last != self.last_input or elapsed < 60000):
            raise RuntimeError("Activité Windows détectée, contribution arrêtée")
        return elapsed

    def wait(self, deadline: float) -> None:
        print("Attente de 60 s d’inactivité Windows, sans réservation.", flush=True)
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError("Inactivité non atteinte à temps")
            if self.check_input() >= 60000:
                self.last_input = win32api.GetLastInputInfo()
                self.check_input()
                return
            time.sleep(0.5)

    def check_resources(self) -> None:
        self.check_input()
        if psutil.cpu_percent(interval=0.1) >= 50:
            raise RuntimeError("Charge CPU élevée")
        if psutil.virtual_memory().available < 2**30:
            raise RuntimeError("Moins de 1 Gio de RAM disponible")
        cards = gpu_inventory()
        card = cards[0] if len(cards) == 1 else None
        offered, reason = availability(
            card, datetime.now().hour, self.check_input(), self.policy
        )
        if not offered:
            raise RuntimeError(reason)


def contribute(
    token: str, job: UUID, vendor: str, *, idle: IdleGate | None = None
) -> None:
    started = time.monotonic()
    deadline = started + 120
    requests = 0
    if idle:
        if vendor != "auto":
            raise ValueError("Le mode inactif exige une tâche automatique")
        idle.wait(deadline)
        idle.check_resources()

    def send(command: dict[str, object]) -> dict[str, object]:
        nonlocal requests
        for _ in range(3):
            if idle:
                if command["action"] == "reserve":
                    idle.check_resources()
                else:
                    idle.check_input()
            if time.monotonic() >= deadline:
                raise TimeoutError("Durée de contribution dépassée")
            requests += 1
            reply = exchange(token, {"job": str(job), **command}, gpu=True)
            if reply.get("state") != "conflict":
                return reply
            time.sleep(0.4)
        raise ValueError("Tâche indisponible ou réservation expirée")

    if vendor == "auto":
        automatic(send, idle)
        print(f"Agent : {requests} requêtes HTTPS · {time.monotonic() - started:.3f} s")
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


def available() -> dict[str, Runner]:
    runners: dict[str, Runner] = {}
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
    return runners


def schedule(costs: dict[str, float], indices: list[int]) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = {name: [] for name in costs}
    for index in indices:
        name = min(
            costs,
            key=lambda key: (costs[key] * (len(groups[key]) + 1), len(groups[key])),
        )
        groups[name].append(index)
    return {name: group for name, group in groups.items() if group}


def execute(
    pool: ThreadPoolExecutor,
    runners: dict[str, Runner],
    groups: dict[str, list[int]],
    *,
    failover: bool = False,
) -> list[Block]:
    # Each OpenCL queue and its output buffer belong to exactly one thread per batch.
    def compute(name: str, indices: list[int]) -> list[Block]:
        return [(index, name, *runners[name](index)) for index in indices]

    if len(groups) == 1 and (not failover or len(runners) == 1):
        name, indices = next(iter(groups.items()))
        return compute(name, indices)
    futures = {
        name: pool.submit(compute, name, indices) for name, indices in groups.items()
    }
    blocks = []
    retry = []
    for name, future in futures.items():
        try:
            blocks.extend(future.result())
        except RuntimeError as error:
            if not failover:
                raise
            print(f"{name} retiré : {error}")
            del runners[name]
            retry.extend(groups[name])
    if retry:
        if not runners:
            raise RuntimeError("Plus de GPU disponible, lots à réattribuer")
        blocks.extend(compute(next(iter(runners)), retry))
    return blocks


def benchmark() -> None:
    runners = available()
    indices = list(range(8))
    modes = {name: {name: indices} for name in runners}
    if len(runners) > 1:
        modes["parallèle"] = schedule(dict.fromkeys(runners, 1.0), indices)
    scores = {}
    with ThreadPoolExecutor(max_workers=len(runners)) as pool:
        for mode, groups in modes.items():
            if "nvidia" in groups:
                check_card(gpu_inventory())
            samples = []
            for trial in range(6):
                started = time.perf_counter()
                blocks = execute(pool, runners, groups)
                elapsed = (time.perf_counter() - started) * 1000
                ordered = [data for _, _, data, _ in sorted(blocks)]
                matrix = b"".join(
                    data[offset : offset + 256]
                    for offset in range(0, SIZE // 4, 256)
                    for data in ordered
                )
                if (
                    hashlib.sha256(matrix).hexdigest()
                    != "b1facd1e0de99fda6a6375283b7f529737f8ad7d8ff3a58dc15020accc0dc3b2"
                ):
                    raise ValueError("Matrice locale incorrecte")
                if trial:
                    samples.append(elapsed)
            scores[mode] = median(samples)
            print(f"{mode} · 8 lots vérifiés · médiane : {scores[mode]:.3f} ms")
    print("Mode local le plus rapide :", min(scores, key=scores.__getitem__))


def automatic(
    send: Callable[[dict[str, object]], dict[str, object]], idle: IdleGate | None = None
) -> None:
    if idle:
        run = engine("nvidia", 64)

        def guarded(index: int) -> tuple[bytes, int]:
            idle.check_resources()
            return run(index)

        runners: dict[str, Runner] = {"nvidia": guarded}
    else:
        runners = available()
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

    processed: set[int] = set()
    with ThreadPoolExecutor(max_workers=len(runners)) as pool:
        while True:
            reply = send({"action": "reserve"})
            if reply.get("state") == "completed":
                break
            if reply.get("state") == "waiting":
                time.sleep(2)
                continue
            items = reply.get("reservations")
            if (
                reply.get("state") != "work"
                or not isinstance(items, list)
                or not 1 <= len(items) <= 4
            ):
                raise ValueError("Groupe de réservations invalide")
            leases: dict[int, str] = {}
            for item in items:
                if not isinstance(item, dict) or set(item) != {"index", "lease"}:
                    raise ValueError("Lot inattendu")
                index, lease = reservation({"state": "work", **item}, 8)
                if index in processed or index in leases or lease in leases.values():
                    raise ValueError("Réservation dupliquée")
                leases[index] = lease
            if "nvidia" in runners:
                try:
                    sample()
                except RuntimeError as error:
                    print(f"NVIDIA retirée : {error}")
                    del runners["nvidia"]
            if not runners:
                raise RuntimeError("Plus de GPU disponible, lot à réattribuer")
            costs = {
                name: times[name] / counts[name] if counts[name] else 1.0
                for name in runners
            }
            groups = schedule(costs, list(leases))
            results = []
            for index, name, data, micros in execute(
                pool, runners, groups, failover=True
            ):
                times[name] += micros
                counts[name] += 1
                results.append(
                    {
                        "lease": leases[index],
                        "data": encode(data, SIZE // 4),
                        "accelerator": name,
                        "kernelUs": micros,
                    }
                )
            print(f"Groupe : {len(results)} lot(s) · {', '.join(groups)}", flush=True)
            result = send({"action": "submit", "blocks": results})
            processed.update(leases)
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
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--job", type=UUID)
    mode.add_argument("--benchmark", action="store_true")
    parser.add_argument("--vendor", choices=("intel", "nvidia", "auto"))
    parser.add_argument("--idle-window", nargs=2, type=int, metavar=("DEBUT", "FIN"))
    parser.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    if bool(args.vendor) != bool(args.job):
        parser.error("--vendor requis uniquement avec --job")
    if args.idle_window and args.vendor != "auto":
        parser.error("--idle-window nécessite --job et --vendor auto")
    if args.job and not DEVICE.exists():
        raise SystemExit("Inscrire le PC avant de contribuer")
    timer = threading.Timer(120, expire)
    timer.daemon = True
    timer.start()
    try:
        if args.benchmark:
            benchmark()
        else:
            gate = IdleGate(*args.idle_window) if args.idle_window else None
            contribute(device(), args.job, args.vendor, idle=gate)
    except (
        OSError,
        HTTPException,
        ValueError,
        RuntimeError,
        win32api.error,
        subprocess.SubprocessError,
    ) as error:
        raise SystemExit(f"Contribution GPU interrompue : {error}") from None
    finally:
        timer.cancel()
