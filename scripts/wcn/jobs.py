"""Classification locale bornée, sans exécution de code fourni par le modèle."""

import csv
import io
import json
import logging
import sqlite3
import threading
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from http.client import HTTPException
from pathlib import Path

MAX_BYTES = 256 * 1024
MAX_ROWS = 200
MAX_TEXT = 2000
ACTIVE = ("running", "cancelling")
logger = logging.getLogger(__name__)


def read_csv(content: str, delimiter: str) -> tuple[list[str], list[list[str]]]:
    if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_BYTES:
        raise ValueError("CSV trop volumineux : 256 Kio maximum.")
    if delimiter not in (",", ";", "\t"):
        raise ValueError("Séparateur CSV incorrect.")
    reader = csv.reader(
        io.StringIO(content.lstrip("\ufeff"), newline=""),
        delimiter=delimiter,
        strict=True,
    )
    header = next(reader, None)
    if (
        not header
        or len(header) > 50
        or any(not h.strip() or len(h) > 100 for h in header)
    ):
        raise ValueError("En-tête CSV requis : 1 à 50 noms de colonnes non vides.")
    if len(set(header)) != len(header):
        raise ValueError("Noms de colonnes dupliqués.")
    rows = []
    for row in reader:
        if not row:
            continue
        if len(row) != len(header):
            raise ValueError(f"Ligne {reader.line_num} : nombre de colonnes incorrect.")
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise ValueError("CSV trop long : 200 entrées maximum.")
    if not rows:
        raise ValueError("Le CSV ne contient aucune entrée.")
    return header, rows


def validate_answer(answer: str, categories: list[str]) -> dict[str, str]:
    result = json.loads(answer)
    if (
        not isinstance(result, dict)
        or set(result) != {"category", "reason"}
        or result["category"] not in categories
        or not isinstance(result["reason"], str)
        or not 1 <= len(result["reason"].strip()) <= 1000
    ):
        raise ValueError("Réponse IA invalide : catégorie ou justification incorrecte.")
    return result


class Jobs:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.worker: threading.Thread | None = None
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, state TEXT NOT NULL, payload TEXT NOT NULL,
                results TEXT NOT NULL, model TEXT NOT NULL DEFAULT '',
                error TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            db.execute(
                "UPDATE jobs SET state='interrupted', error=? WHERE state IN ('running','cancelling')",
                ("Portail interrompu. Aucune reprise automatique.",),
            )

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def snapshot(self, job_id: str | None = None) -> dict | None:
        with self.connect() as db:
            row = (
                db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
                if job_id
                else db.execute(
                    "SELECT * FROM jobs ORDER BY rowid DESC LIMIT 1"
                ).fetchone()
            )
        if row is None:
            if job_id:
                raise ValueError("Traitement inconnu.")
            return None
        identifier, state, payload, results, model, error, created = row
        data, outputs = json.loads(payload), json.loads(results)
        return {
            "id": identifier,
            "state": state,
            "total": len(data["texts"]),
            "processed": len(outputs),
            "succeeded": sum(r["state"] == "succeeded" for r in outputs),
            "failed": sum(r["state"] == "failed" for r in outputs),
            "categories": data["categories"],
            "column": data["column"],
            "model": model,
            "error": error,
            "created": created,
        }

    def prepare(
        self, content: str, delimiter: str, column: str, categories: list[str]
    ) -> dict:
        header, rows = read_csv(content, delimiter)
        if column not in header:
            raise ValueError("Colonne à analyser inconnue.")
        if (
            not isinstance(categories, list)
            or not 2 <= len(categories) <= 8
            or any(
                not isinstance(c, str) or not c.strip() or len(c) > 64
                for c in categories
            )
            or len(set(categories)) != len(categories)
        ):
            raise ValueError(
                "Indiquez 2 à 8 catégories distinctes, de 64 caractères maximum."
            )
        texts = [row[header.index(column)] for row in rows]
        if any(not text.strip() or len(text) > MAX_TEXT for text in texts):
            raise ValueError(
                "Chaque texte doit contenir 1 à 2 000 caractères, sans troncature."
            )
        with self.lock, self.connect() as db:
            if db.execute(
                "SELECT 1 FROM jobs WHERE state IN ('running','cancelling','prepared')"
            ).fetchone():
                raise ValueError(
                    "Terminez ou annulez le traitement existant avant un nouvel import."
                )
            identifier = str(uuid.uuid4())
            db.execute(
                "INSERT INTO jobs(id,state,payload,results) VALUES (?,'prepared',?,'[]')",
                (
                    identifier,
                    json.dumps(
                        {"texts": texts, "categories": categories, "column": column}
                    ),
                ),
            )
        return self.snapshot(identifier)

    def start(self, identifier: str, engine) -> dict:
        with self.lock:
            if not engine.lock.acquire(False):
                raise ValueError("Moteur occupé par une autre opération.")
            started = False
            try:
                if not engine.process or engine.process.poll() is not None:
                    raise ValueError(
                        "Chargez un modèle local avant de lancer le traitement."
                    )
                with self.connect() as db:
                    row = db.execute(
                        "SELECT state,payload FROM jobs WHERE id=?", (identifier,)
                    ).fetchone()
                    if not row or row[0] != "prepared":
                        raise ValueError("Traitement non préparé ou déjà lancé.")
                    db.execute(
                        "UPDATE jobs SET state='running',model=? WHERE id=?",
                        (engine.model_identity, identifier),
                    )
                    started = True
                self.cancel.clear()
                self.worker = threading.Thread(
                    target=self.run,
                    args=(identifier, json.loads(row[1]), engine.classify, engine.lock),
                    daemon=True,
                )
                self.worker.start()
            except (OSError, ValueError, sqlite3.Error, RuntimeError):
                try:
                    if started:
                        with self.connect() as db:
                            db.execute(
                                "UPDATE jobs SET state='failed',error=? WHERE id=?",
                                ("Impossible de démarrer le worker local.", identifier),
                            )
                finally:
                    engine.lock.release()
                raise
        return self.snapshot(identifier)

    def stop(self, identifier: str) -> dict:
        with self.lock, self.connect() as db:
            row = db.execute(
                "SELECT state FROM jobs WHERE id=?", (identifier,)
            ).fetchone()
            if not row:
                raise ValueError("Traitement inconnu.")
            if row[0] == "prepared":
                db.execute(
                    "UPDATE jobs SET state='cancelled' WHERE id=?", (identifier,)
                )
            elif row[0] in ACTIVE:
                self.cancel.set()
                db.execute(
                    "UPDATE jobs SET state='cancelling' WHERE id=?", (identifier,)
                )
        return self.snapshot(identifier)

    def run(self, identifier: str, payload: dict, classify: Callable, engine_lock):
        results = []
        state, error = "completed", ""
        try:
            for index, text in enumerate(payload["texts"], 1):
                if self.cancel.is_set():
                    break
                try:
                    answer = validate_answer(
                        classify(text, payload["categories"]), payload["categories"]
                    )
                    output = {
                        "index": index,
                        "state": "succeeded",
                        **answer,
                        "error": "",
                    }
                except (ValueError, KeyError, TypeError, IndexError) as exc:
                    output = {
                        "index": index,
                        "state": "failed",
                        "category": "",
                        "reason": "",
                        "error": str(exc),
                    }
                results.append(output)
                with self.connect() as db:
                    db.execute(
                        "UPDATE jobs SET results=? WHERE id=?",
                        (json.dumps(results), identifier),
                    )
            if any(r["state"] == "failed" for r in results):
                state = "completed_with_errors"
        except (OSError, HTTPException, sqlite3.Error) as exc:
            logger.exception("Échec du traitement local %s", identifier)
            state, error = "failed", str(exc)
        finally:
            try:
                with self.lock, self.connect() as db:
                    if self.cancel.is_set():
                        state = "cancelled"
                    db.execute(
                        "UPDATE jobs SET state=?,error=? WHERE id=?",
                        (state, error, identifier),
                    )
            except sqlite3.Error:
                logger.exception(
                    "Impossible de finaliser le traitement local %s", identifier
                )
            finally:
                engine_lock.release()

    def export(self, identifier: str, format_name: str) -> dict:
        snapshot = self.snapshot(identifier)
        if snapshot["state"] in (*ACTIVE, "prepared"):
            raise ValueError("Attendez la fin ou l'annulation avant d'exporter.")
        with self.connect() as db:
            payload, results = db.execute(
                "SELECT payload,results FROM jobs WHERE id=?", (identifier,)
            ).fetchone()
        data = json.loads(payload)
        outputs = {r["index"]: r for r in json.loads(results)}
        rows = [
            {
                "index": i,
                "text": text,
                **{
                    k: outputs.get(i, {}).get(k, default)
                    for k, default in (
                        ("state", "not_processed"),
                        ("category", ""),
                        ("reason", ""),
                        ("error", ""),
                    )
                },
                "model": snapshot["model"],
            }
            for i, text in enumerate(data["texts"], 1)
        ]
        if format_name == "jsonl":
            content = (
                "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n"
            )
        elif format_name == "csv":
            out = io.StringIO(newline="")
            writer = csv.DictWriter(out, fieldnames=list(rows[0]))
            writer.writeheader()
            for row in rows:
                # Neutralise les formules lors de l'ouverture dans un tableur.
                writer.writerow(
                    {
                        k: "'" + v
                        if isinstance(v, str)
                        and v.lstrip().startswith(("=", "+", "-", "@"))
                        else v
                        for k, v in row.items()
                    }
                )
            content = out.getvalue()
        else:
            raise ValueError("Format d'export inconnu.")
        return {
            "filename": f"classification-{identifier}.{format_name}",
            "content": content,
        }
