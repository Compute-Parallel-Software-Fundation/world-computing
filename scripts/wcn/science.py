"""One approved CPU kernel; no execution of notebook-supplied code."""

import csv
import hashlib
import io
import json
import logging
import math
import os
import platform
import random
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, overload

if TYPE_CHECKING:
    from science_ssh import SSHWorker

KERNEL = "monte_carlo_pi_v1"
BATCH_SIZE = 10_000
MAX_SAMPLES = 10_000_000
MAX_SECONDS = 60
PENDING = ("prepared", "running", "cancelling")
TERMINAL = ("completed", "cancelled", "interrupted", "failed")
logger = logging.getLogger(__name__)


@contextmanager
def profile_lock(folder: Path, name: str = "agent.lock"):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / name).open("a+b") as lock:
        lock.seek(0, os.SEEK_END)
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def batch_seed(seed: int, index: int) -> int:
    return int.from_bytes(
        hashlib.sha256(f"{KERNEL}:{seed}:{index}".encode("ascii")).digest(), "big"
    )


def count_hits(seed: int, index: int, samples: int) -> int:
    generator = random.Random(batch_seed(seed, index))
    hits = 0
    for _ in range(samples):
        x, y = generator.random(), generator.random()
        hits += x * x + y * y <= 1.0
    return hits


def estimate(hits: int, samples: int) -> dict:
    if not samples:
        return {"estimate": None, "ci95": None}
    proportion = hits / samples
    z = 1.959963984540054
    denominator = 1 + z * z / samples
    center = (proportion + z * z / (2 * samples)) / denominator
    radius = (
        z
        * math.sqrt(
            proportion * (1 - proportion) / samples + z * z / (4 * samples * samples)
        )
        / denominator
    )
    return {
        "estimate": 4 * proportion,
        "ci95": [max(0.0, 4 * (center - radius)), min(4.0, 4 * (center + radius))],
    }


class ScienceJobs:
    def __init__(self, path: Path, remote_worker: "SSHWorker | None" = None):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.worker: threading.Thread | None = None
        self.remote_worker = remote_worker
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS science_jobs (
                id TEXT PRIMARY KEY, state TEXT NOT NULL, seed INTEGER NOT NULL,
                samples INTEGER NOT NULL, batches TEXT NOT NULL DEFAULT '[]',
                elapsed REAL NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
                python TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                kernel TEXT NOT NULL DEFAULT 'monte_carlo_pi_v1',
                batch_size INTEGER NOT NULL DEFAULT 10000,
                workers TEXT NOT NULL DEFAULT '["local"]'
            )""")
            columns = {row[1] for row in db.execute("PRAGMA table_info(science_jobs)")}
            if "workers" not in columns:
                db.execute(
                    """ALTER TABLE science_jobs ADD COLUMN workers TEXT NOT NULL DEFAULT '["local"]'"""
                )
            db.execute(
                "UPDATE science_jobs SET state='interrupted',error=? WHERE state IN ('running','cancelling')",
                ("Portail interrompu ; aucune reprise automatique.",),
            )

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def capabilities() -> dict:
        return {
            "kernel": KERNEL,
            "min_samples": 1000,
            "max_samples": MAX_SAMPLES,
            "batch_size": BATCH_SIZE,
            "max_seconds": MAX_SECONDS,
            "worker": "local",
            "parallelism": 1,
            "remote_execution": False,
        }

    def action(self, route: str, data: dict) -> dict:
        fields = {
            "/science/capabilities": (set(), set()),
            "/science/prepare": ({"samples", "seed"}, set()),
            "/science/start": ({"id"}, {"consent"}),
            "/science/status": ({"id"}, set()),
            "/science/cancel": ({"id"}, set()),
            "/science/result": ({"id"}, {"allow_partial"}),
            "/science/export": ({"id", "format"}, {"allow_partial"}),
        }
        if route not in fields:
            raise ValueError("Action scientifique inconnue.")
        required, optional = fields[route]
        if not required <= data.keys() or data.keys() - required - optional:
            raise ValueError(
                "Paramètres scientifiques manquants ou non pris en charge."
            )
        if "id" in data and not isinstance(data["id"], str):
            raise TypeError("Identifiant scientifique incorrect.")
        if route == "/science/capabilities":
            return {
                **self.capabilities(),
                "worker": "distributed" if self.remote_worker else "local",
                "parallelism": len(self.workers),
                "workers": self.workers,
                "remote_execution": self.remote_worker is not None,
                "transport": "ssh" if self.remote_worker else "local",
            }
        if route == "/science/prepare":
            return self.prepare(data["samples"], data["seed"])
        if route == "/science/start":
            return self.start(data["id"], data.get("consent", False))
        if route == "/science/status":
            return self.snapshot(data["id"])
        if route == "/science/cancel":
            return self.stop(data["id"])
        if route == "/science/result":
            return self.result(data["id"], data.get("allow_partial", False))
        return self.export(data["id"], data["format"], data.get("allow_partial", False))

    @property
    def workers(self) -> list[str]:
        return ["local", "raspberry"] if self.remote_worker else ["local"]

    @overload
    def snapshot(self, identifier: str) -> dict: ...

    @overload
    def snapshot(self, identifier: None = None) -> dict | None: ...

    def snapshot(self, identifier: str | None = None) -> dict | None:
        if identifier is not None and not isinstance(identifier, str):
            raise TypeError("Identifiant scientifique incorrect.")
        with self.connect() as db:
            row = (
                db.execute(
                    "SELECT * FROM science_jobs WHERE id=?", (identifier,)
                ).fetchone()
                if identifier is not None
                else db.execute(
                    "SELECT * FROM science_jobs ORDER BY rowid DESC LIMIT 1"
                ).fetchone()
            )
        if row is None:
            if identifier is not None:
                raise ValueError("Simulation inconnue.")
            return None
        (
            identifier,
            state,
            seed,
            samples,
            encoded,
            elapsed,
            error,
            python,
            created,
            kernel,
            batch_size,
            workers_json,
        ) = row
        workers = json.loads(workers_json)
        batches = json.loads(encoded)
        processed = sum(batch["samples"] for batch in batches)
        hits = sum(batch["hits"] for batch in batches)
        return {
            "id": identifier,
            "state": state,
            "kernel": kernel,
            "seed": seed,
            "requested_samples": samples,
            "processed_samples": processed,
            "hits": hits,
            "progress": processed / samples,
            "processed_batches": len(batches),
            "total_batches": (samples + batch_size - 1) // batch_size,
            "elapsed_seconds": elapsed,
            "error": error,
            "python": python,
            "created": created,
            "worker": "distributed" if len(workers) > 1 else "local",
            "parallelism": len(workers),
            "workers": workers,
            "batch_size": batch_size,
            "batches": batches,
            **estimate(hits, processed),
        }

    def prepare(self, samples: int, seed: int) -> dict:
        if type(samples) is not int or type(seed) is not int:
            raise TypeError("Nombre de points et graine doivent être des entiers.")
        if not 1000 <= samples <= MAX_SAMPLES or not 0 <= seed <= 2**32 - 1:
            raise ValueError("Points : 1 000 à 10 000 000 ; graine : 0 à 2³²−1.")
        with self.lock, self.connect() as db:
            if db.execute(
                "SELECT 1 FROM science_jobs WHERE state IN ('prepared','running','cancelling')"
            ).fetchone():
                raise ValueError("Terminez ou annulez la simulation existante.")
            identifier = str(uuid.uuid4())
            db.execute(
                "INSERT INTO science_jobs(id,state,seed,samples,python,kernel,batch_size,workers) VALUES (?,'prepared',?,?,?,?,?,?)",
                (
                    identifier,
                    seed,
                    samples,
                    platform.python_version(),
                    KERNEL,
                    BATCH_SIZE,
                    json.dumps(self.workers),
                ),
            )
        return self.snapshot(identifier)

    def start(self, identifier: str, consent: bool) -> dict:
        if consent is not True:
            raise ValueError(
                "Confirmez explicitement le calcul sur les workers annoncés (consent=True)."
            )
        with self.lock:
            with self.connect() as db:
                row = db.execute(
                    "SELECT state,seed,samples,kernel,batch_size,workers FROM science_jobs WHERE id=?",
                    (identifier,),
                ).fetchone()
                if not row or row[0] != "prepared":
                    raise ValueError("Simulation non préparée ou déjà lancée.")
                if row[3] != KERNEL or row[4] != BATCH_SIZE:
                    raise ValueError(
                        "Kernel ou partition incompatible ; annulez ce plan et préparez une nouvelle simulation."
                    )
                if json.loads(row[5]) != self.workers:
                    raise ValueError(
                        "Workers modifiés ; annulez ce plan et préparez une nouvelle simulation."
                    )
                if self.worker and self.worker.is_alive():
                    raise ValueError("Worker scientifique encore occupé.")
                db.execute(
                    "UPDATE science_jobs SET state='running' WHERE id=?", (identifier,)
                )
            self.cancel.clear()
            self.worker = threading.Thread(
                target=self.run,
                args=(identifier, row[1], row[2]),
                daemon=True,
            )
            try:
                self.worker.start()
            except RuntimeError:
                with self.connect() as db:
                    db.execute(
                        "UPDATE science_jobs SET state='failed',error=? WHERE id=?",
                        ("Impossible de démarrer le worker scientifique.", identifier),
                    )
                raise
        return self.snapshot(identifier)

    def stop(self, identifier: str) -> dict:
        with self.lock, self.connect() as db:
            row = db.execute(
                "SELECT state FROM science_jobs WHERE id=?", (identifier,)
            ).fetchone()
            if not row:
                raise ValueError("Simulation inconnue.")
            if row[0] == "prepared":
                db.execute(
                    "UPDATE science_jobs SET state='cancelled' WHERE id=?",
                    (identifier,),
                )
            elif row[0] in ("running", "cancelling"):
                self.cancel.set()
                db.execute(
                    "UPDATE science_jobs SET state='cancelling' WHERE id=?",
                    (identifier,),
                )
        return self.snapshot(identifier)

    def compute_batches(self, seed: int, samples: int, started: float):
        specifications = [
            {"index": index, "samples": min(BATCH_SIZE, samples - offset)}
            for index, offset in enumerate(range(0, samples, BATCH_SIZE))
        ]
        chunk_size = min(5, (len(specifications) + 1) // 2) if self.remote_worker else 1
        with ThreadPoolExecutor(max_workers=1) as pool:
            for offset in range(
                0, len(specifications), 2 * chunk_size if self.remote_worker else 1
            ):
                if self.cancel.is_set():
                    break
                remaining = MAX_SECONDS - (time.monotonic() - started)
                if remaining <= 0:
                    raise TimeoutError(
                        "Limite de 60 secondes atteinte ; résultats partiels conservés."
                    )
                local = specifications[offset : offset + chunk_size]
                remote = (
                    specifications[offset + chunk_size : offset + 2 * chunk_size]
                    if self.remote_worker
                    else []
                )
                future = (
                    pool.submit(
                        self.remote_worker.compute, seed, remote, min(12.0, remaining)
                    )
                    if remote and self.remote_worker
                    else None
                )
                for spec in local:
                    if self.cancel.is_set():
                        break
                    if time.monotonic() - started >= MAX_SECONDS:
                        raise TimeoutError("Budget scientifique expiré.")
                    yield {
                        **spec,
                        "hits": count_hits(seed, spec["index"], spec["samples"]),
                        "worker": "local",
                        "python": platform.python_version(),
                    }
                if future is not None:
                    yield from future.result()

    def run(self, identifier: str, seed: int, samples: int):
        started = time.monotonic()
        batches = []
        error = ""
        finished = False
        try:
            with profile_lock(self.path.parent, "cpu.lock"):
                for batch in self.compute_batches(seed, samples, started):
                    batches.append(batch)
                    batches.sort(key=lambda item: item["index"])
                    with self.connect() as db:
                        db.execute(
                            "UPDATE science_jobs SET batches=?,elapsed=? WHERE id=?",
                            (
                                json.dumps(batches),
                                time.monotonic() - started,
                                identifier,
                            ),
                        )
                if time.monotonic() - started > MAX_SECONDS:
                    raise TimeoutError(
                        "Budget scientifique expiré ; résultat partiel conservé."
                    )
            finished = True
        except (OSError, ValueError, TypeError, RuntimeError, sqlite3.Error) as exc:
            logger.exception("Échec du calcul scientifique")
            error = str(exc)
        finally:
            if not finished and not error:
                error = "Worker interrompu par une erreur inattendue."
                logger.error(error)
            with self.lock, self.connect() as db:
                state = (
                    "failed"
                    if error
                    else "cancelled"
                    if self.cancel.is_set()
                    else "completed"
                )
                db.execute(
                    "UPDATE science_jobs SET state=?,elapsed=?,error=? WHERE id=?",
                    (state, time.monotonic() - started, error, identifier),
                )

    def result(self, identifier: str, allow_partial: bool = False) -> dict:
        if type(allow_partial) is not bool:
            raise TypeError("allow_partial doit être un booléen.")
        result = self.snapshot(identifier)
        if result["state"] not in TERMINAL or not result["processed_samples"]:
            raise ValueError("Aucun résultat terminé disponible.")
        if result["state"] != "completed" and not allow_partial:
            raise ValueError(
                "Simulation non terminée ; résultat partiel uniquement (allow_partial=True)."
            )
        return result

    def export(self, identifier: str, format: str, allow_partial: bool = False) -> dict:
        result = self.result(identifier, allow_partial)
        if format == "json":
            content = json.dumps(result, ensure_ascii=False, indent=2)
        elif format == "csv":
            output = io.StringIO(newline="")
            writer = csv.writer(output)
            provenance = result["worker"] == "distributed"
            writer.writerow(
                ["job_id", "kernel", "state", "seed", "batch_index", "samples", "hits"]
                + (["worker", "python"] if provenance else [])
            )
            for batch in result["batches"]:
                writer.writerow(
                    [
                        identifier,
                        result["kernel"],
                        result["state"],
                        result["seed"],
                        batch["index"],
                        batch["samples"],
                        batch["hits"],
                    ]
                    + ([batch["worker"], batch["python"]] if provenance else [])
                )
            content = output.getvalue()
        else:
            raise ValueError("Export scientifique : CSV ou JSON uniquement.")
        return {
            "filename": f"wcn-monte-carlo-{identifier}.{format}",
            "content": content,
        }

    def close(self):
        current = self.snapshot()
        if current and current["state"] in PENDING:
            self.stop(current["id"])
        if self.worker and self.worker.is_alive():
            self.worker.join(15)
            if self.worker.is_alive():
                raise RuntimeError("Le worker scientifique n'a pas terminé son arrêt.")
