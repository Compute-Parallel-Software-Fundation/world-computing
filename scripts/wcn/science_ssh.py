"""Opt-in fixed Monte-Carlo batches over a separately approved SSH identity."""

import argparse
import ipaddress
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from science import BATCH_SIZE, KERNEL, MAX_SAMPLES, count_hits, profile_lock

COMMAND = "wcn-monte-carlo-v1"
MAX_INPUT = 2048


def validate_chunk(payload: object) -> tuple[int, list[dict]]:
    if not isinstance(payload, dict) or set(payload) != {"kernel", "seed", "batches"}:
        raise ValueError("Requête de calcul fixe incorrecte.")
    if payload["kernel"] != KERNEL:
        raise ValueError("Kernel scientifique non pris en charge.")
    seed, batches = payload["seed"], payload["batches"]
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Graine incorrecte.")
    if not isinstance(batches, list) or not 1 <= len(batches) <= 5:
        raise ValueError("Un à cinq lots fixes requis.")
    indices = set()
    for batch in batches:
        if not isinstance(batch, dict) or set(batch) != {"index", "samples"}:
            raise ValueError("Paramètres de lot incorrects.")
        index, samples = batch["index"], batch["samples"]
        if (
            type(index) is not int
            or not 0 <= index < (MAX_SAMPLES + BATCH_SIZE - 1) // BATCH_SIZE
            or index in indices
            or type(samples) is not int
            or not 1 <= samples <= BATCH_SIZE
        ):
            raise ValueError("Index dupliqué ou bornes du lot incorrectes.")
        indices.add(index)
    return seed, batches


def compute_chunk(payload: object, profile: Path) -> dict:
    seed, batches = validate_chunk(payload)
    with profile_lock(profile, "cpu.lock"):
        results = [
            {
                **batch,
                "hits": count_hits(seed, batch["index"], batch["samples"]),
                "worker": "raspberry",
                "python": platform.python_version(),
            }
            for batch in batches
        ]
    return {"kernel": KERNEL, "batches": results}


class SSHWorker:
    def __init__(self, host: str, user: str, identity_file: Path, known_hosts: Path):
        ipaddress.IPv4Address(host)
        if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", user):
            raise ValueError("Utilisateur SSH incorrect.")
        for path in (identity_file, known_hosts):
            if not path.is_absolute() or not path.is_file():
                raise ValueError(
                    "Clé dédiée et fichier de confiance SSH absolus requis."
                )
        records = [
            line.split()
            for line in known_hosts.read_text("ascii").splitlines()
            if line and not line.startswith("#")
        ]
        if (
            len(records) != 1
            or len(records[0]) != 3
            or records[0][:2] != [host, "ssh-ed25519"]
        ):
            raise ValueError(
                "Une empreinte ED25519 explicitement approuvée pour ce worker est requise."
            )
        null = "NUL" if os.name == "nt" else "/dev/null"
        self.command = [
            "ssh",
            "-F",
            null,
            "-T",
            "-i",
            str(identity_file),
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "BatchMode=yes",
            "-o",
            "PasswordAuthentication=no",
            "-o",
            "KbdInteractiveAuthentication=no",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "HostKeyAlgorithms=ssh-ed25519",
            "-o",
            f"UserKnownHostsFile={known_hosts}",
            "-o",
            f"GlobalKnownHostsFile={null}",
            "-o",
            "ConnectTimeout=5",
            "-o",
            "ConnectionAttempts=1",
            "-l",
            user,
            host,
            COMMAND,
        ]

    @classmethod
    def from_config(cls, path: Path) -> "SSHWorker":
        config = json.loads(path.read_text("utf-8"))
        if not isinstance(config, dict) or set(config) != {
            "host",
            "user",
            "identity_file",
            "known_hosts",
        }:
            raise ValueError("Configuration SSH scientifique incorrecte.")
        if not all(isinstance(value, str) for value in config.values()):
            raise TypeError("Champs SSH textuels requis.")
        return cls(
            config["host"],
            config["user"],
            Path(config["identity_file"]),
            Path(config["known_hosts"]),
        )

    def compute(self, seed: int, batches: list[dict], timeout: float) -> list[dict]:
        payload = {"kernel": KERNEL, "seed": seed, "batches": batches}
        validate_chunk(payload)
        try:
            result = subprocess.run(
                self.command,
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                "Délai du worker SSH dépassé ; calcul interrompu."
            ) from exc
        if result.returncode:
            raise RuntimeError(
                f"Worker SSH indisponible : {result.stderr[:500].strip()}"
            )
        if len(result.stdout) > 8192:
            raise ValueError("Réponse SSH trop volumineuse.")
        response = json.loads(result.stdout)
        if (
            not isinstance(response, dict)
            or set(response) != {"kernel", "batches"}
            or response["kernel"] != KERNEL
        ):
            raise ValueError("Version de réponse scientifique SSH incorrecte.")
        returned = response["batches"]
        if not isinstance(returned, list) or len(returned) != len(batches):
            raise ValueError("Lots SSH manquants ou supplémentaires.")
        for expected, actual in zip(batches, returned, strict=True):
            if (
                not isinstance(actual, dict)
                or set(actual) != {"index", "samples", "hits", "worker", "python"}
                or type(actual["index"]) is not int
                or type(actual["samples"]) is not int
                or actual["index"] != expected["index"]
                or actual["samples"] != expected["samples"]
                or type(actual["hits"]) is not int
                or not 0 <= actual["hits"] <= expected["samples"]
                or actual["worker"] != "raspberry"
                or not isinstance(actual["python"], str)
                or not re.fullmatch(r"\d+\.\d+\.\d+", actual["python"])
            ):
                raise ValueError("Comptages ou provenance SSH incorrects.")
        return returned


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true", required=True)
    parser.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args()
    if os.name == "nt" or os.environ.get("SSH_ORIGINAL_COMMAND") != COMMAND:
        raise ValueError("Entrée réservée à la clé SSH de calcul restreinte.")
    import resource
    import signal

    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024**2, 256 * 1024**2))
    signal.alarm(15)
    data = sys.stdin.buffer.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        raise ValueError("Requête scientifique trop volumineuse.")
    print(json.dumps(compute_chunk(json.loads(data), args.profile)), flush=True)


if __name__ == "__main__":
    main()
