"""Collecte privée : une mesure JSON par connexion TLS, sans commande distante."""

import argparse
import asyncio
import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import delete, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import Node, Reading, engine
from monitoring import retention
from private_tls import check_address, server_credentials
from telemetry import Sample

logger = logging.getLogger("ocn.collector")


def record(alias: str, identity: UUID, sample: Sample) -> bytes:
    with Session(engine) as db, db.begin():
        db.execute(text("LOCK TABLE nodes IN SHARE ROW EXCLUSIVE MODE"))
        now = datetime.now(UTC)
        db.execute(delete(Node).where(Node.expires_at <= now))
        node = db.get(Node, identity)
        if node is None:
            names = list(db.scalars(select(Node.name)))
            if alias in names or len(names) >= 3:
                return b"CONFLICT\n"
            # Aucune valeur de jeton HTTP n'est émise pour une identité mTLS.
            node = Node(id=identity, name=alias, token_hash=secrets.token_bytes(32))
            db.add(node)
        elif node.name != alias or node.telemetry is None:
            return b"CONFLICT\n"
        if node.last_seen and now - node.last_seen < timedelta(seconds=2):
            return b"BUSY\n"
        node.gpu = sample.gpu
        node.vram_total_mib = sample.vram_total_mib
        node.vram_free_mib = sample.vram_free_mib
        node.telemetry = sample.model_dump()
        db.add(
            Reading(
                recorded_at=now,
                node_id=identity,
                cpu_percent=sample.cpu_percent,
                gpu_percent=sample.gpu_percent,
                power_w=sample.power_w,
            )
        )
        node.last_seen = now
        node.expires_at = now + timedelta(minutes=5)
    logger.info("Signal reçu : %s", alias)
    return b"OK\n"


async def serve(host: str, folder: Path, peers: list[str]) -> None:
    check_address(host)
    ctx, allowed = server_credentials(folder, peers)
    slots = asyncio.Semaphore(3)

    async def receive(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            peer = writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
            if peer not in allowed or slots.locked():
                return
            async with slots:
                data = await asyncio.wait_for(reader.readline(), timeout=5)
                sample = Sample.model_validate_json(data)
                identity = UUID(bytes=hashlib.sha256(peer).digest()[:16])
                result = await asyncio.to_thread(
                    record, allowed[peer], identity, sample
                )
                writer.write(result)
                await writer.drain()
        except (ValidationError, ValueError, TimeoutError, ConnectionError):
            logger.warning("Signal invalide ou connexion interrompue")
        except SQLAlchemyError:
            logger.exception("Registre indisponible")
        finally:
            writer.close()

    server = await asyncio.start_server(
        receive,
        host,
        9443,
        ssl=ctx,
        limit=4096,
        ssl_handshake_timeout=5,
        ssl_shutdown_timeout=3,
        backlog=8,
    )
    async with server, retention():
        logger.info("Collecteur actif sur %s:9443", host)
        await server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("folder", type=Path)
    parser.add_argument("peers", nargs="+")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(serve(args.host, args.folder, args.peers))
    except KeyboardInterrupt:
        logger.info("Collecteur arrêté")
