"""Approbation locale d'une invitation mTLS, hors du portail public."""

import argparse
import hashlib
import ipaddress
import os
from datetime import UTC, datetime
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509.oid import ExtendedKeyUsageOID


def approve(
    folder: Path, alias: str, source: Path, fingerprint: str, host: str | None
) -> None:
    if alias not in {"server", "beta", "gamma"}:
        raise ValueError("Rôle d'invitation invalide")
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != fingerprint.strip().lower():
        raise ValueError("Empreinte SHA-256 différente")
    cert = x509.load_pem_x509_certificate(raw)
    if raw.strip().replace(b"\r\n", b"\n") != cert.public_bytes(Encoding.PEM).strip():
        raise ValueError("Seul un certificat public OCN est accepté")
    now = datetime.now(UTC)
    if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
        raise ValueError("Certificat hors validité")
    cert.verify_directly_issued_by(cert)
    server = alias == "server"
    purpose = (
        ExtendedKeyUsageOID.SERVER_AUTH if server else ExtendedKeyUsageOID.CLIENT_AUTH
    )
    if cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca or list(
        cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    ) != [purpose]:
        raise ValueError("Rôle du certificat incompatible")
    if server:
        address = ipaddress.IPv4Address(host or "")
        if address not in ipaddress.IPv4Network(
            "100.64.0.0/10"
        ) or address not in cert.extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        ).value.get_values_for_type(x509.IPAddress):
            raise ValueError("Adresse Tailscale non certifiée")
    elif host:
        raise ValueError("Adresse réservée au serveur")
    local = "agent" if server else "server"
    if (
        not (folder / f"{local}.crt").is_file()
        or not (folder / f"{local}.key").is_file()
    ):
        raise ValueError("Configurer d'abord le rôle local dans l'installateur")
    with (folder / f"{alias}.crt").open("xb") as output:
        output.write(raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("alias", choices=["server", "beta", "gamma"])
    parser.add_argument("certificate", type=Path)
    parser.add_argument("--host", help="IPv4 Tailscale attendue pour server")
    args = parser.parse_args()
    network = Path(os.environ["LOCALAPPDATA"]) / "OCN" / "desktop" / "network"
    approve(
        network,
        args.alias,
        args.certificate,
        input("SHA-256 confirmé par un second canal : "),
        args.host,
    )
    print("Identité approuvée. Relancez OCN pour activer cette confiance.")
