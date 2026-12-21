"""Diagnostic CUDA local à charge fixe, sans entrée distante ni modèle."""

import argparse
import ctypes as c
import hashlib
import os
import subprocess
import sys
import time
from contextlib import ExitStack
from http.client import HTTPException
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "node-agent"))
from agent import gpu_inventory

N = 512
ROWS = N // 4


def check_card(cards: list[dict[str, Any]]) -> float:
    if len(cards) != 1:
        raise RuntimeError("Une seule carte NVIDIA mesurable est requise")
    card = cards[0]
    for key, limit in (("temperature_c", 75), ("power_w", 75), ("usage_percent", 50)):
        value = card[key]
        if value is None or not 0 <= value < limit:
            raise RuntimeError(f"Mesure absente ou seuil atteint : {key} ({limit})")
    if card["free_mib"] < 1024:
        raise RuntimeError("Moins de 1 Gio de VRAM libre")
    return float(card["power_w"])


def checked(status: int) -> None:
    if status:
        raise RuntimeError(f"Erreur CUDA ou cuBLAS ({status})")


def benchmark(
    folder: Path, *, half: int | None = None, digests: list[str] | None = None
) -> dict[str, float]:
    if half is not None and (type(half) is not int or half not in (0, 1)):
        raise ValueError("Demi-matrice invalide")
    parts = range(4) if half is None else range(2 * half, 2 * half + 2)
    with ExitStack() as stack:
        if sys.platform == "linux":
            runtime = c.CDLL(str(folder / "libcudart.so.12"))
            blas = c.CDLL(str(folder / "libcublas.so.12"))
        else:
            stack.enter_context(os.add_dll_directory(str(folder)))
            runtime = c.CDLL(str(folder / "cudart64_13.dll"))
            blas = c.CDLL(str(folder / "cublas64_13.dll"))
        count = c.c_int()
        checked(runtime.cudaGetDeviceCount(c.byref(count)))
        if count.value != 1:
            raise RuntimeError("Sélection CUDA ambiguë")
        handle = c.c_void_p()
        checked(blas.cublasCreate_v2(c.byref(handle)))
        stack.callback(blas.cublasDestroy_v2, handle)

        def allocate(elements: int) -> c.c_void_p:
            ptr = c.c_void_p()
            checked(runtime.cudaMalloc(c.byref(ptr), c.c_size_t(elements * 4)))
            stack.callback(runtime.cudaFree, ptr)
            return ptr

        a, b, out = allocate(ROWS * N), allocate(N * N), allocate(ROWS * N)
        alpha, beta = c.c_float(1), c.c_float(0)
        right = (c.c_float * (N * N))(*(1 + (i // N) % 5 for i in range(N * N)))
        result = (c.c_float * (ROWS * N))()
        checked(runtime.cudaMemcpy(b, right, c.c_size_t(c.sizeof(right)), 1))
        watts = check_card(gpu_inventory())
        start = time.perf_counter()
        last = start
        energy = active = 0.0
        for part in parts:
            # cuBLAS stores columns contiguously. Each row/column pair has an exact integer product.
            factors = [1 + (part * ROWS + i) % 7 for i in range(ROWS)]
            left = (c.c_float * (ROWS * N))(*(factors * N))
            checked(runtime.cudaMemcpy(a, left, c.c_size_t(c.sizeof(left)), 1))
            if time.perf_counter() - start > 5:
                raise RuntimeError("Fenêtre de test dépassée")
            before = time.perf_counter()
            checked(
                blas.cublasSgemm_v2(
                    handle,
                    0,
                    0,
                    ROWS,
                    N,
                    N,
                    c.byref(alpha),
                    a,
                    ROWS,
                    b,
                    N,
                    c.byref(beta),
                    out,
                    ROWS,
                )
            )
            checked(runtime.cudaDeviceSynchronize())
            active += time.perf_counter() - before
            checked(runtime.cudaMemcpy(result, out, c.c_size_t(c.sizeof(result)), 2))
            if any(
                v != N * factors[i % ROWS] * (1 + (i // ROWS) % 5)
                for i, v in enumerate(result)
            ):
                raise RuntimeError(f"Résultat incorrect au lot {part + 1}")
            if digests is not None:
                digests.append(hashlib.sha256(bytes(result)).hexdigest())
            time.sleep(0.1)
            sample = check_card(gpu_inventory())
            now = time.perf_counter()
            energy += (sample + watts) / 2 * (now - last)
            last, watts = now, sample
        if half is None:
            print(
                f"CUDA · 4/4 lots vérifiés · {N} × {N} · {active * 1000:.2f} ms synchronisées"
            )
            print(
                f"Carte entière : {energy / (last - start):.2f} W moyens · ≈ {energy:.2f} J sur {last - start:.2f} s"
            )
        return {"ms": active * 1000, "watts": energy / (last - start), "joules": energy}


if __name__ == "__main__":
    from station import accelerators

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--share",
        action="store_true",
        help="Envoyer le diagnostic numérique à l’administration OCN",
    )
    args = parser.parse_args()
    try:
        devices = accelerators(ROOT)
        for device, _name, free, _server in devices:
            print(f"{device} : {free} Mio libres")
        if not any(device.startswith("CUDA") for device, *_ in devices):
            raise RuntimeError("CUDA indisponible · Vulkan en détection seule")
        check_card(gpu_inventory())
        metrics = benchmark(ROOT / "cuda")
        if args.share:
            from cloud_agent import device as identity
            from cloud_agent import send

            send(
                identity(),
                {
                    "gpuProbe": {
                        **metrics,
                        "cuda": 1,
                        "vulkan": sum(d[0].startswith("Vulkan") for d in devices),
                    }
                },
            )
            print("Diagnostic partagé avec l’administration OCN.")
    except (
        OSError,
        RuntimeError,
        HTTPException,
        subprocess.SubprocessError,
        ValueError,
    ) as error:
        raise SystemExit(f"Diagnostic arrêté : {error}") from None
