"""Démarre l'API et une instance privée de llama.cpp sur ce PC."""

import argparse
import asyncio
import hashlib
import logging
import os
import re
import secrets
import subprocess
import time
from http.client import HTTPConnection
from pathlib import Path

import uvicorn

from distribution import Dispatcher, work
from gguf_catalog import identify
from inference import MODEL, PORT
from private_tls import check_address


def wait_ready(process: subprocess.Popen[bytes], key: str) -> None:
    for _ in range(120):
        if process.poll() is not None:
            raise SystemExit(
                f"Arrêt de llama.cpp (code {process.returncode}). Vérifier le modèle, le port et le périphérique."
            )
        client = HTTPConnection("127.0.0.1", PORT, timeout=1)
        try:
            client.request("GET", "/health")
            if client.getresponse().status == 200:
                client.close()
                client.request(
                    "GET", "/v1/models", headers={"Authorization": f"Bearer {key}"}
                )
                if client.getresponse().status == 200 and process.poll() is None:
                    return
                raise SystemExit("Authentification du moteur local impossible")
        except (ConnectionRefusedError, TimeoutError):
            pass
        finally:
            client.close()
        time.sleep(0.5)
    raise SystemExit("Le moteur local n'est pas prêt")


async def coordinate(
    host: str, folder: Path, peers: list[str], digest: str, port: int
) -> None:
    import main as api

    pool = Dispatcher(digest)
    config = uvicorn.Config(
        api.app, host="127.0.0.1", port=port, access_log=False, proxy_headers=False
    )
    async with await pool.listen(host, folder, peers):
        api.dispatcher = pool
        try:
            await uvicorn.Server(config).serve()
        finally:
            api.dispatcher = None
            for peer in pool.peers.values():
                peer.writer.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--server", required=True, type=Path, help="Exécutable llama-server vérifié"
    )
    parser.add_argument("--model", required=True, type=Path, help="Modèle GGUF local")
    parser.add_argument(
        "--device", required=True, help="Nom renvoyé par --list-devices"
    )
    parser.add_argument("--port", type=int, default=58421, help="Port local de FastAPI")
    parser.add_argument(
        "--layer-split", help="Budgets relatifs en Mio de deux GPU Vulkan"
    )
    parser.add_argument(
        "--desktop",
        action="store_true",
        help="Servir le tableau de bord local du lanceur Windows",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--coordinate", help="IPv4 locale ou Tailscale du coordinateur de calcul"
    )
    mode.add_argument(
        "--join", help="Rejoindre le coordinateur comme agent de calcul sans API"
    )
    parser.add_argument(
        "--folder", type=Path, help="Dossier privé des certificats mTLS"
    )
    parser.add_argument(
        "--peers",
        nargs="+",
        help="Alias explicitement autorisés à recevoir les questions",
    )
    args = parser.parse_args()
    if args.layer_split is not None and (
        not re.fullmatch(r"Vulkan\d+,Vulkan\d+", args.device)
        or len(set(args.device.split(","))) != 2
        or not re.fullmatch(r"[1-9]\d{0,6},[1-9]\d{0,6}", args.layer_split)
    ):
        parser.error(
            "Deux périphériques Vulkan distincts et deux budgets positifs requis"
        )
    if args.desktop and args.join:
        parser.error("Un contributeur ne sert pas le tableau de bord")
    if (args.coordinate or args.join) is not None:
        check_address(args.coordinate or args.join)
        if not args.folder or not args.folder.is_dir():
            parser.error("Un dossier de certificats est requis")
    if bool(args.coordinate) != bool(args.peers):
        parser.error("--coordinate et --peers sont indissociables")
    if not args.server.is_file() or not args.model.is_file():
        parser.error("Exécutable ou modèle absent")
    with args.model.open("rb") as model:
        if model.read(4) != b"GGUF":
            parser.error("Format GGUF attendu")
        model.seek(0)
        digest = hashlib.file_digest(model, "sha256").hexdigest()
    try:
        known = identify(args.model.name, digest)
    except ValueError as error:
        parser.error(str(error))
    if not 1024 <= args.port <= 65535 or args.port == PORT:
        parser.error("Port API invalide")
    key = secrets.token_hex(32)
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "PATH",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "HOME",
        }
    }
    env["LLAMA_API_KEY"] = key
    command = [
        str(args.server.resolve()),
        "--model",
        str(args.model.resolve()),
        "--device",
        args.device,
        "--gpu-layers",
        "all",
        "--alias",
        MODEL,
        "--host",
        "127.0.0.1",
        "--port",
        str(PORT),
        "--parallel",
        "1",
        "--ctx-size",
        "4096",
        "--offline",
        "--no-webui",
        "--no-slots",
        "--no-cache-prompt",
        "--cache-ram",
        "0",
        "--no-mmproj",
        "--log-disable",
    ]
    if args.layer_split:
        command.extend(
            [
                "--split-mode",
                "layer",
                "--tensor-split",
                args.layer_split,
                "--fit",
                "off",
            ]
        )
    if known:
        command.extend(["--reasoning", "off"])
        os.environ["OCN_MODEL_LABEL"] = known.name.replace("-", " ", 1).replace(
            "-", " · "
        )
    else:
        os.environ["OCN_MODEL_LABEL"] = MODEL
    with subprocess.Popen(command, env=env) as process:
        try:
            wait_ready(process, key)
            os.environ["OCN_MODEL_SHA256"] = digest
            os.environ["OCN_MODEL_BYTES"] = str(args.model.stat().st_size)
            os.environ["OCN_MODEL_DEVICE"] = args.device
            os.environ["OCN_LLAMA_KEY"] = key
            if args.join:
                logging.basicConfig(level=logging.INFO)
                asyncio.run(work(args.join, args.folder, digest, process))
                return
            if args.desktop:
                from desktop import enable_desktop
                from main import app

                enable_desktop(
                    app,
                    Path(__file__).resolve().parents[1] / "web" / "dist",
                    args.port,
                )
            if args.coordinate:
                asyncio.run(
                    coordinate(
                        args.coordinate, args.folder, args.peers, digest, args.port
                    )
                )
            else:
                uvicorn.run(
                    "main:app",
                    host="127.0.0.1",
                    port=args.port,
                    access_log=False,
                    proxy_headers=False,
                )
        except KeyboardInterrupt:
            logging.getLogger(__name__).info("Arrêt de l'inférence")
        finally:
            if process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    main()
