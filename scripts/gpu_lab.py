"""Banc privé OCN : deux demi-matrices fixes, sans serveur ni entrée réseau."""

import argparse
import hashlib
import json
import math
import re
import secrets
import struct
import subprocess
import sys
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()


def reference(part: int) -> str:
    # FP32 little-endian, colonnes contiguës comme la sortie de cuBLAS.
    digest = hashlib.sha256()
    for col in range(512):
        scale = 512 * (1 + col % 5)
        digest.update(
            struct.pack(
                "<128f",
                *(scale * (1 + row % 7) for row in range(part * 128, (part + 1) * 128)),
            )
        )
    return digest.hexdigest()


def worker(run: str, half: int, simulate: bool) -> dict[str, Any]:
    if (
        not re.fullmatch("[0-9a-f]{32}", run)
        or type(half) is not int
        or half not in (0, 1)
    ):
        raise ValueError("Identifiant ou demi-matrice invalide")
    hashes: list[str] = []
    result: dict[str, Any] = {"run": run, "half": half, "hashes": hashes}
    if simulate:
        for part in (half * 2, half * 2 + 1):
            values = array(
                "f",
                (
                    512 * (1 + (part * 128 + i % 128) % 7) * (1 + i // 128 % 5)
                    for i in range(65536)
                ),
            )
            if sys.byteorder != "little":
                values.byteswap()
            hashes.append(hashlib.sha256(values.tobytes()).hexdigest())
        result["mode"] = "simulation"
    else:
        if sys.platform != "linux":
            raise RuntimeError("Agent CUDA réservé aux VM Linux du laboratoire")
        if {nic.name for nic in Path("/sys/class/net").iterdir()} != {"lo"}:
            raise RuntimeError("Espace réseau privé requis")
        sys.path.insert(0, str(HERE.parent / "windows"))
        from gpu_probe import benchmark, check_card, gpu_inventory

        check_card(gpu_inventory())
        result["metrics"] = benchmark(
            Path("/usr/local/cuda/lib64"), half=half, digests=hashes
        )
        result["mode"] = "cuda"
    return result


def verify(run: str, reports: list[dict[str, Any]], simulate: bool) -> None:
    if len(reports) != 2 or not re.fullmatch("[0-9a-f]{32}", run):
        raise ValueError("Deux rapports et un identifiant de session sont requis")
    fields = {"run", "half", "hashes", "mode"}
    if not simulate:
        fields.add("metrics")
    for half, report in enumerate(reports):
        if (
            not isinstance(report, dict)
            or set(report) != fields
            or report["run"] != run
            or type(report["half"]) is not int
            or report["half"] != half
            or report["mode"] != ("simulation" if simulate else "cuda")
            or report["hashes"] != [reference(2 * half), reference(2 * half + 1)]
        ):
            raise ValueError(f"Rapport incorrect pour la demi-matrice {half}")
        if not simulate:
            metrics = report["metrics"]
            if not isinstance(metrics, dict) or set(metrics) != {
                "ms",
                "watts",
                "joules",
            }:
                raise ValueError("Mesures incomplètes")
            for key, limit in (("ms", 10000), ("watts", 75), ("joules", 1500)):
                value = metrics[key]
                if (
                    type(value) not in (int, float)
                    or not 0 < value <= limit
                    or not math.isfinite(value)
                ):
                    raise ValueError(f"Mesure incorrecte : {key}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    parser.add_argument("--simulate", action="store_true")
    action.add_argument("--worker", type=int, choices=(0, 1))
    action.add_argument("--verify", type=Path, nargs=2, metavar=("VM0", "VM1"))
    parser.add_argument("--run")
    args = parser.parse_args()
    if args.verify and args.simulate:
        parser.error("La validation CUDA refuse la simulation")
    if not args.simulate and args.worker is None and not args.verify:
        parser.error("Choisir --simulate, --worker ou --verify")
    if args.simulate and args.worker is None:
        run = secrets.token_hex(16)

        def launch(half: int) -> dict[str, Any]:
            output = subprocess.check_output(
                [
                    sys.executable,
                    "-I",
                    str(HERE),
                    "--worker",
                    str(half),
                    "--simulate",
                    "--run",
                    run,
                ],
                timeout=20,
            )
            return json.loads(output)

        with ThreadPoolExecutor(max_workers=2) as pool:
            verify(run, list(pool.map(launch, (0, 1))), True)
        print("Simulation CPU : 2 processus, 4/4 lots vérifiés, aucun GPU utilisé.")
    elif not args.run:
        parser.error("--run requis")
    elif args.worker is not None:
        print(json.dumps(worker(args.run, args.worker, args.simulate), allow_nan=False))
    else:
        reports = []
        for path in args.verify:
            with path.open("rb") as stream:
                data = stream.read(2049)
            if len(data) > 2048:
                raise ValueError("Rapport trop volumineux")
            reports.append(json.loads(data))
        verify(args.run, reports, False)
        print("4/4 lots vérifiés. Mesures déclarées :", [r["metrics"] for r in reports])


if __name__ == "__main__":
    main()
