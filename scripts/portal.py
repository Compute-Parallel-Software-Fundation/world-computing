"""Construit le site statique sans exposer le serveur d'administration."""

import argparse
import hashlib
import re
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
SITE = DIST / "portal"
SOURCE = ROOT / "apps" / "portal"
CLIENT = DIST / "OpenCompute-Offline-x64.exe"


def sources(output: Path) -> None:
    patterns = (
        "LICENSE",
        "*.md",
        "*-OCN.cmd",
        ".gitignore",
        "compose.yaml",
        ".github/workflows/portal.yml",
        "infrastructure/init.sql",
        "docs/*.md",
        "scripts/portal.py",
        "scripts/windows/*.py",
        "scripts/windows/*.cmd",
        "scripts/windows/*.iss",
        "scripts/windows/*.cs",
        "scripts/windows/package*.json",
        "scripts/windows/requirements.*",
        "apps/portal/*.html",
        "apps/portal/*.css",
        "apps/portal/*.js",
        "apps/api/*.py",
        "apps/api/alembic.ini",
        "apps/api/migrations/**/*.py",
        "apps/api/Dockerfile",
        "apps/api/.dockerignore",
        "apps/api/*.in",
        "apps/api/*.txt",
        "apps/node-agent/*.py",
        "apps/node-agent/*.in",
        "apps/node-agent/*.txt",
        "apps/split/*.py",
        "apps/split/requirements.*",
        "apps/web/Dockerfile",
        "apps/web/.dockerignore",
        "apps/web/*.json",
        "apps/web/nginx.conf",
        "apps/web/index.html",
        "apps/web/vite.config.mjs",
        "apps/web/src/*.ts",
        "apps/web/src/*.tsx",
        "apps/web/src/*.css",
    )
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for pattern in patterns:
            for path in sorted(ROOT.glob(pattern)):
                if path.is_symlink() or path.suffix in {
                    ".key",
                    ".crt",
                    ".env",
                    ".dpapi",
                }:
                    raise ValueError(f"Fichier non publiable : {path}")
                archive.write(path, path.relative_to(ROOT))


def build(release: bool) -> None:
    script = (ROOT / "scripts/windows/installer.iss").read_text(encoding="utf-8")
    match = re.search(r'#define Version "(\d+\.\d+\.\d+)"', script)
    if not match:
        raise ValueError("Version de l'installateur manquante")
    version = match[1]
    with CLIENT.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    SITE.mkdir(exist_ok=True)
    assets = DIST if release else SITE
    prefix = (
        f"https://github.com/OpenSource4Manufacturing/world-computing/releases/download/v{version}/"
        if release
        else "./"
    )
    if not release:
        shutil.copyfile(CLIENT, SITE / CLIENT.name)
    elif (SITE / CLIENT.name).exists():
        raise ValueError("Créer la version Pages dans un dossier de sortie neuf")
    archive = assets / "OpenCompute-source.zip"
    sources(archive)
    (assets / "SHA256SUMS").write_text(f"{digest}  {CLIENT.name}\n", encoding="ascii")
    for name in ("portal.css", "portal.js"):
        shutil.copyfile(SOURCE / name, SITE / name)
    for src, dst in (
        ("LICENSE", "LICENSE.txt"),
        ("CONTRIBUTING.md", "contribuer.txt"),
        ("SECURITY.md", "securite.txt"),
        ("docs/trois-pc.md", "guide.txt"),
        ("docs/modele-partage.md", "split.txt"),
    ):
        shutil.copyfile(ROOT / src, SITE / dst)
    page = (SOURCE / "index.html").read_text(encoding="utf-8")
    values = {
        "SHA256": digest,
        "VERSION": version,
        "SIZE": str(round(CLIENT.stat().st_size / 1e6)),
        "SOURCE": prefix + archive.name,
        "DOWNLOAD": prefix + CLIENT.name,
    }
    (SITE / "index.html").write_text(
        re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], page), encoding="utf-8"
    )
    print(f"v{version}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", action="store_true")
    build(parser.parse_args().release)
