import ipaddress
import re
import ssl
from pathlib import Path


def check_address(host: str) -> None:
    address = ipaddress.IPv4Address(host)
    if str(address) != "127.0.0.1" and address not in ipaddress.IPv4Network(
        "100.64.0.0/10"
    ):
        raise ValueError("Adresse locale ou IPv4 Tailscale requise")


def server_credentials(
    folder: Path, peers: list[str]
) -> tuple[ssl.SSLContext, dict[bytes, str]]:
    if not 1 <= len(peers) <= 3:
        raise ValueError("Un à trois certificats attendus")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(folder / "server.crt", folder / "server.key")
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    allowed: dict[bytes, str] = {}
    for alias in peers:
        if (
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", alias)
            or alias == "server"
        ):
            raise ValueError("Alias invalide")
        pem = (folder / f"{alias}.crt").read_text(encoding="ascii")
        cert = ssl.PEM_cert_to_DER_cert(pem)
        if cert in allowed or alias in allowed.values():
            raise ValueError("Certificat ou alias dupliqué")
        allowed[cert] = alias
        ctx.load_verify_locations(cadata=pem)
    return ctx, allowed
