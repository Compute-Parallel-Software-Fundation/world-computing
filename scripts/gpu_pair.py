"""Test privé OpenCL à deux processus, une seule matrice et une seule connexion."""

import argparse
import hashlib
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from gpu_lab import reference

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "apps" / "api"))
sys.path.insert(0, str(HERE.parent / "windows"))
from private_tls import check_address, server_credentials
from station import identity

PORT = 9446
N = 512
HALF = N // 2
SIZE = HALF * N * 4
MAGIC = b"OCN-GPU/1\0"
KERNEL = """
__kernel void multiply(__global const float *a, __global const float *b,
                       __global float *out) {
    int row = get_global_id(0), col = get_global_id(1);
    float total = 0;
    for (int k = 0; k < 512; k++)
        total += a[k * get_global_size(0) + row] * b[col * 512 + k];
    out[col * get_global_size(0) + row] = total;
}
"""


def compatible(vendor: str) -> list:
    import pyopencl as cl

    return [
        d
        for platform in cl.get_platforms()
        for d in platform.get_devices(cl.device_type.GPU)
        if vendor in d.vendor.lower()
        and d.available
        and d.compiler_available
        and d.endian_little
    ]


def engine(vendor: str, rows: int) -> Callable[[int], tuple[bytes, int]]:
    import numpy as np
    import pyopencl as cl

    devices = compatible(vendor)
    if len(devices) != 1:
        raise RuntimeError(f"{vendor} : une seule carte OpenCL compatible requise")
    device = devices[0]
    print(f"GPU : {device.name} · {device.version}", flush=True)
    if vendor == "nvidia":
        from gpu_probe import check_card, gpu_inventory

        check_card(gpu_inventory())
    context = cl.Context([device])
    queue = cl.CommandQueue(
        context, properties=cl.command_queue_properties.PROFILING_ENABLE
    )
    kernel = cl.Program(context, KERNEL).build().multiply
    right = np.repeat(1 + np.arange(N) % 5, N).astype("<f4")
    flags = cl.mem_flags
    b = cl.Buffer(context, flags.READ_ONLY | flags.COPY_HOST_PTR, hostbuf=right)
    out = cl.Buffer(context, flags.WRITE_ONLY, rows * N * 4)

    def run(index: int) -> tuple[bytes, int]:
        left = np.tile(1 + (np.arange(rows) + index * rows) % 7, N).astype("<f4")
        a = cl.Buffer(context, flags.READ_ONLY | flags.COPY_HOST_PTR, hostbuf=left)
        result = np.empty(rows * N, dtype="<f4")
        event = kernel(queue, (rows, N), None, a, b, out)
        cl.enqueue_copy(queue, result, out, wait_for=[event], is_blocking=True)
        micros = max(1, round((event.profile.end - event.profile.start) / 1000))
        return result.tobytes(), micros

    return run


def prepare(vendor: str, half: int) -> Callable[[], bytes]:
    run = engine(vendor, HALF)

    def compute() -> bytes:
        data, micros = run(half)
        print(f"{vendor} · lot {half + 1} · noyau : {micros / 1000:.3f} ms", flush=True)
        return data

    return compute


def assemble(first: bytes, second: bytes) -> bytes:
    if len(first) != SIZE or len(second) != SIZE:
        raise ValueError("Demi-matrice incomplète")
    stride = HALF * 4
    matrix = b"".join(
        block[i : i + stride]
        for i in range(0, SIZE, stride)
        for block in (first, second)
    )
    for part in range(4):
        offset = part * stride // 2
        values = b"".join(
            matrix[i : i + stride // 2] for i in range(offset, len(matrix), N * 4)
        )
        if hashlib.sha256(values).hexdigest() != reference(part):
            raise ValueError(f"Résultat incorrect au lot {part + 1}")
    return matrix


def receive(channel: ssl.SSLSocket, size: int) -> bytes:
    data = bytearray()
    deadline = time.monotonic() + 30
    while len(data) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Délai de réception dépassé")
        channel.settimeout(remaining)
        chunk = channel.recv(size - len(data))
        if not chunk:
            raise ConnectionError("Transmission incomplète")
        data.extend(chunk)
    return bytes(data)


def join(host: str, folder: Path, vendor: str) -> None:
    check_address(host)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    context.load_verify_locations(cafile=str(folder / "server.crt"))
    context.load_cert_chain(folder / "agent.crt", folder / "agent.key")
    run = prepare(vendor, 1)
    with (
        socket.create_connection((host, PORT), timeout=10) as sock,
        context.wrap_socket(sock, server_hostname=host) as channel,
    ):
        request = receive(channel, len(MAGIC) + 32)
        if not request.startswith(MAGIC):
            raise ValueError("Protocole inconnu")
        channel.sendall(request + run())
        if receive(channel, 2) != b"OK":
            raise ValueError("Résultat non confirmé")


def coordinate(host: str, folder: Path, vendor: str, local: Path | None = None) -> None:
    check_address(host)
    context, allowed = server_credentials(folder, ["beta"])
    run = prepare(vendor, 0)
    with socket.socket() as listener:
        listener.bind((host, PORT))
        listener.listen(1)
        listener.settimeout(60)
        print(f"Attente de beta sur {host}:{PORT} · 60 s maximum", flush=True)
        child = None
        if local:
            child = subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    str(HERE),
                    "join",
                    "--folder",
                    str(local),
                    "--vendor",
                    "intel",
                ]
            )
        try:
            sock, _ = listener.accept()
            with sock:
                sock.settimeout(10)
                with context.wrap_socket(sock, server_side=True) as channel:
                    if channel.getpeercert(binary_form=True) not in allowed:
                        raise PermissionError("Agent non approuvé")
                    print(f"beta authentifié · {channel.version()}")
                    request = MAGIC + secrets.token_bytes(32)
                    if vendor == "nvidia":
                        from gpu_probe import check_card, gpu_inventory

                        check_card(gpu_inventory())
                    start = time.monotonic()
                    channel.sendall(request)
                    first = run()
                    if receive(channel, len(request)) != request:
                        raise ValueError("Session incorrecte")
                    matrix = assemble(first, receive(channel, SIZE))
                    channel.sendall(b"OK")
                    print(
                        f"4/4 lots vérifiés · {len(matrix) // 4} valeurs FP32 · échange et vérification : {time.monotonic() - start:.3f} s"
                    )
                    print("SHA-256 :", hashlib.sha256(matrix).hexdigest())
            if child and child.wait(timeout=10):
                raise RuntimeError("Échec du second agent")
        finally:
            if child and child.poll() is None:
                child.kill()
                child.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=("local", "init-server", "init-agent", "serve", "join")
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--vendor", choices=("intel", "nvidia"))
    args = parser.parse_args()
    check_address(args.host)
    if args.mode == "local":
        if args.host != "127.0.0.1" or args.folder or args.vendor:
            parser.error("Le test local ne prend aucune option")
        with tempfile.TemporaryDirectory() as tmp:
            server, agent = Path(tmp) / "a", Path(tmp) / "b"
            identity(server, "server", args.host)
            identity(agent, "agent", args.host)
            shutil.copyfile(server / "server.crt", agent / "server.crt")
            shutil.copyfile(agent / "agent.crt", server / "beta.crt")
            coordinate(args.host, server, "nvidia", agent)
        return
    if not args.folder:
        parser.error("--folder requis")
    if args.mode.startswith("init-"):
        identity(
            args.folder, "server" if args.mode == "init-server" else "agent", args.host
        )
        return
    if not args.vendor:
        parser.error("--vendor requis")
    if args.mode == "serve":
        coordinate(args.host, args.folder, args.vendor)
    else:
        join(args.host, args.folder, args.vendor)


if __name__ == "__main__":
    main()
