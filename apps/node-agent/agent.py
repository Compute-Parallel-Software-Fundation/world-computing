"""Sonde locale Windows/Linux. Aucun calcul ni port entrant."""

import argparse
import csv
import hashlib
import ipaddress
import json
import logging
import os
import platform
import re
import socket
import ssl
import subprocess
import time
from pathlib import Path

import psutil

MIB = 1024**2
logger = logging.getLogger("ocn.agent")


def gpu_inventory() -> list[dict[str, object]]:
    smi = (
        Path(os.environ["SystemRoot"]) / "System32" / "nvidia-smi.exe"
        if os.name == "nt"
        else Path("/usr/bin/nvidia-smi")
    )
    if not smi.is_file():
        return []
    output = subprocess.run(
        [
            str(smi),
            "--query-gpu=name,memory.total,memory.free,utilization.gpu,temperature.gpu,power.draw",
            "--format=csv,noheader,nounits",
        ],
        text=True,
        capture_output=True,
        check=True,
        timeout=5,
    )
    return [
        {
            "name": name,
            "total_mib": int(total),
            "free_mib": int(free),
            "usage_percent": int(usage) if usage.isdigit() else None,
            "temperature_c": int(temp) if temp.isdigit() else None,
            "power_w": float(power) if power.replace(".", "", 1).isdigit() else None,
        }
        for name, total, free, usage, temp, power in csv.reader(
            output.stdout.splitlines(), skipinitialspace=True
        )
    ]


def gpu_sample() -> dict[str, object]:
    cards = gpu_inventory()
    if not cards:
        return {"gpu": None, "vram_total_mib": 0, "vram_free_mib": 0}
    first = cards[0]
    return {
        "gpu": first["name"],
        "vram_total_mib": first["total_mib"],
        "vram_free_mib": first["free_mib"],
        "gpu_percent": first["usage_percent"],
        "temperature_c": first["temperature_c"],
        "power_w": first["power_w"],
    }


def measure(*, inventory: bool = False) -> dict[str, object]:
    ram = psutil.virtual_memory()
    cpu = platform.processor() or platform.machine()
    if os.name == "nt":
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        ) as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    else:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.partition(":")[2].strip()
                break
    return {
        "cpu": cpu,
        "cores": psutil.cpu_count(logical=False) or psutil.cpu_count(),
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "ram_mib": ram.total // MIB,
        "available_mib": ram.available // MIB,
        "disk_free_mib": psutil.disk_usage(os.getcwd()).free // MIB,
        **({"cards": gpu_inventory()} if inventory else gpu_sample()),
    }


def telemetry_tls() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    return context


def send(host: str, ctx: ssl.SSLContext, sample: dict[str, object]) -> None:
    start = time.monotonic()
    with (
        socket.create_connection((host, 9443), timeout=6) as raw,
        ctx.wrap_socket(raw, server_hostname=host) as channel,
    ):
        sample["latency_ms"] = round((time.monotonic() - start) * 1000, 2)
        channel.sendall(json.dumps(sample).encode() + b"\n")
        with channel.makefile("rb") as stream:
            result = stream.readline(32)
        if result == b"CONFLICT\n":
            raise SystemExit("Alias déjà utilisé ou registre complet")
        if result != b"OK\n":
            raise ConnectionError("Signal non accepté")


def fingerprint(path: Path) -> str:
    with path.open("rb") as file:
        if file.read(4) != b"GGUF":
            raise ValueError("Modèle GGUF attendu")
        file.seek(0)
        return hashlib.file_digest(file, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", help="IPv4 privée Tailscale ; sans adresse, mesure locale uniquement"
    )
    parser.add_argument("--folder", type=Path, default=Path.cwd())
    parser.add_argument(
        "--model",
        type=Path,
        help="GGUF à déclarer par empreinte, sans envoyer son chemin ni ses poids",
    )
    parser.add_argument("--once", action="store_true", help="Un seul signal")
    parser.add_argument(
        "--zone",
        help="Zone déclarée facultative, par exemple FR ou FR-IDF",
        type=str.upper,
    )
    args = parser.parse_args()
    if args.zone is not None and not re.fullmatch(
        r"[A-Z]{2}(-[A-Z0-9]{1,8})?", args.zone
    ):
        parser.error("Zone invalide (ex. FR ou FR-IDF)")
    initial = args.model.stat() if args.model else None
    digest = fingerprint(args.model) if args.model else None

    def sample() -> dict[str, object]:
        values = measure()
        if args.zone:
            values["zone"] = args.zone
        if args.model and initial:
            current = args.model.stat()
            if (initial.st_ino, initial.st_size, initial.st_mtime_ns) != (
                current.st_ino,
                current.st_size,
                current.st_mtime_ns,
            ):
                raise SystemExit("Le modèle a changé. Redémarrez la sonde.")
            values["model_sha256"] = digest
        return values

    if not args.host:
        print(json.dumps(sample(), indent=2))
        return
    address = ipaddress.IPv4Address(args.host)
    if str(address) != "127.0.0.1" and address not in ipaddress.IPv4Network(
        "100.64.0.0/10"
    ):
        parser.error("Adresse locale ou IPv4 Tailscale requise")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    ctx.load_verify_locations(cafile=str(args.folder / "server.crt"))
    ctx.load_cert_chain(args.folder / "agent.crt", args.folder / "agent.key")
    logger.info("Envoi des mesures matérielles uniquement. Ctrl+C pour arrêter.")
    while True:
        try:
            send(args.host, ctx, sample())
            logger.info("Signal accepté")
        except ssl.SSLCertVerificationError:
            raise SystemExit("Certificat du coordinateur non valide")
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            logger.error("Échec du signal : %s", error)
            if args.once:
                raise SystemExit(1)
        if args.once:
            return
        time.sleep(5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Participation arrêtée")
