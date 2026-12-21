"""Profil hors ligne, sélection du moteur et identités de poste."""

import ipaddress
import re
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, Self

import psutil
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Station(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["coordinator", "agent", "worker", "observer"]
    host: str
    zone: str | None = Field(default=None, pattern=r"^[A-Z]{2}(-[A-Z0-9]{1,8})?$")
    model: Path | None

    @model_validator(mode="after")
    def validate_profile(self) -> Self:
        if self.role == "observer":
            if self.host or self.zone or self.model is not None:
                raise ValueError("Observatoire sans réseau privé, zone ni modèle")
            return self
        if (self.host or self.role != "coordinator") and ipaddress.IPv4Address(
            self.host
        ) not in ipaddress.IPv4Network("100.64.0.0/10"):
            raise ValueError("Adresse IPv4 Tailscale du coordinateur requise")
        if self.role == "agent":
            if self.model is not None:
                raise ValueError("La sonde seule ne charge pas de modèle")
        elif (
            self.model is None
            or not self.model.is_absolute()
            or self.model.drive.startswith("\\\\")
        ):
            raise ValueError("Chemin absolu local du modèle requis")
        return self


def identity(folder: Path, name: str, host: str, *, renew: bool = False) -> None:
    folder.mkdir(exist_ok=True)
    cert = folder / f"{name}.crt"
    key = folder / f"{name}.key"
    now = datetime.now(UTC)
    address = ipaddress.IPv4Address(host)
    if cert.exists() or key.exists():
        current = x509.load_pem_x509_certificate(cert.read_bytes())
        private = serialization.load_pem_private_key(key.read_bytes(), password=None)
        if current.public_key() != private.public_key():
            raise ValueError(f"Clé et certificat incompatibles : {folder}")
        if (
            name == "server"
            and address
            not in current.extensions.get_extension_for_class(
                x509.SubjectAlternativeName
            ).value.get_values_for_type(x509.IPAddress)
        ):
            raise ValueError(
                "Adresse du serveur modifiée : préparer une nouvelle identité réseau"
            )
        if current.not_valid_after_utc > now + timedelta(days=1):
            return
        if not renew:
            raise ValueError(
                "Certificat réseau à renouveler : relancer l'installation et échanger les certificats publics"
            )
    secret = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    usage = (
        ExtendedKeyUsageOID.SERVER_AUTH
        if name == "server"
        else ExtendedKeyUsageOID.CLIENT_AUTH
    )
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(secret.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(True, False, False, False, False, False, False, False, False),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([usage]), critical=False)
    )
    if name == "server":
        builder = builder.add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(address)]), critical=False
        )
    signed = builder.sign(secret, hashes.SHA256())
    key.write_bytes(
        secret.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    cert.write_bytes(signed.public_bytes(serialization.Encoding.PEM))


def accelerators(root: Path) -> list[tuple[str, str, int, Path]]:
    devices: list[tuple[str, str, int, Path]] = []
    for backend in ("cuda", "vulkan"):
        server = root / backend / "llama-server.exe"
        try:
            result = subprocess.run(
                [server, "--list-devices"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=20,
                check=False,
            )
        except subprocess.TimeoutExpired:
            print(f"Détection {backend} hors délai")
            continue
        if result.returncode:
            print(f"{backend} indisponible (code {result.returncode})")
            continue
        for device, name, free in re.findall(
            r"(CUDA\d+|Vulkan\d+): ([^\r\n]+) \(\d+ MiB, (\d+) MiB free\)",
            (result.stdout + result.stderr).decode(errors="replace"),
        ):
            devices.append((device, name, int(free), server))
    return devices


def vulkan_pair(root: Path, model: Path) -> tuple[Path, str, str]:
    devices = [d for d in accelerators(root) if d[0].startswith("Vulkan")]
    if len(devices) != 2 or len({d[0] for d in devices}) != 2:
        raise RuntimeError("Deux périphériques Vulkan distincts sont requis")
    # Place the output layer on the dedicated GPU and budget shared RAM separately.
    devices.sort(key=lambda d: "intel" not in d[1].lower())
    ram = psutil.virtual_memory().available // 2**20
    size = (model.stat().st_size + 2**20 - 1) // 2**20
    budgets = [free - 1536 for _, _, free, _ in devices]
    if "intel" in devices[0][1].lower():
        budgets[0] = min(budgets[0], ram - 1536, max(512, size // 8))
    if ram < 1536 or min(budgets) < 512 or sum(budgets) < size:
        raise RuntimeError("Mémoire libre insuffisante pour deux GPU Vulkan")
    return devices[0][3], ",".join(d[0] for d in devices), ",".join(map(str, budgets))


def detect(root: Path, model: Path | None) -> tuple[Path, str] | None:
    print(
        f"{psutil.cpu_count()} processeurs logiques, {psutil.virtual_memory().total // 2**20} Mio RAM"
    )
    size = 0
    if model is not None:
        with model.open("rb") as stream:
            if stream.read(4) != b"GGUF":
                raise ValueError("Fichier GGUF attendu")
        size = model.stat().st_size
    devices = []
    for device, name, free, server in accelerators(root):
        print(f"{device} : {name}, {free} Mio libres")
        devices.append(
            (free * 2**20 >= size, device.startswith("CUDA"), free, server, device)
        )
    if model is None:
        print("Sonde seule : aucun modèle chargé")
        return None
    if not devices:
        raise RuntimeError(
            "Aucun GPU CUDA ou Vulkan disponible. Vérifiez le pilote ou choisissez la sonde seule."
        )
    _, _, _, engine, selected = max(devices)
    print(f"Moteur sélectionné : {selected}")
    return engine, selected
