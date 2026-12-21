"""Construit le site statique sans exposer le serveur d'administration."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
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
        "infra/*.bicep",
        "infra/entra-beta.json",
        "scripts/windows/configure_metrics.ps1",
        "scripts/windows/check_isolation.ps1",
        "scripts/windows/diagnostic.wsb",
        "apps/telemetry/*.js",
        "apps/telemetry/host.json",
        "apps/telemetry/package.json",
        "apps/telemetry/package-lock.json",
        "apps/telemetry/beta/*.js",
        "apps/telemetry/beta/function.json",
        "apps/telemetry/network/index.js",
        "apps/telemetry/network/function.json",
        "apps/telemetry/cpu/index.js",
        "apps/telemetry/cpu/function.json",
        "apps/telemetry/gpu/index.js",
        "apps/telemetry/gpu/function.json",
        "docs/*.md",
        "scripts/portal.py",
        "scripts/gpu_lab.py",
        "scripts/gpu_pair.py",
        "scripts/requirements-gpu-pair.txt",
        "scripts/test_gpu_lab.py",
        "scripts/run_gpu_lab.sh",
        "scripts/windows/*.py",
        "scripts/windows/*.cmd",
        "scripts/windows/*.iss",
        "scripts/windows/*.cs",
        "scripts/windows/package*.json",
        "scripts/windows/requirements.*",
        "apps/portal/*.html",
        "apps/portal/*.css",
        "apps/portal/*.js",
        "apps/community/*.py",
        "apps/community/schema.sql",
        "apps/community/Dockerfile",
        "apps/community/requirements.*",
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
        "apps/web/community.html",
        "apps/web/community.vite.mjs",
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


def showcase() -> None:
    """La vitrine ne publie ni installateur, ni archive du dépôt, ni API."""
    import pycountry

    page = (SOURCE / "index.html").read_text(encoding="utf-8")
    start = page.index('<div class="package">')
    end = page.index("</div>", start)
    page = (
        page[:start]
        + """<div class="package">
        <h3>Prototype en phase de test</h3>
        <p>Les inscriptions et le téléchargement du client Windows ne sont pas encore ouverts au public.</p>
        <a class="button" href="#collectif">Découvrir le collectif ↓</a>
      """
        + page[end:]
    )
    page = page.replace("Télécharger ↓", "Client Windows ↓").replace(
        "Obtenir le client", "Découvrir le client"
    )
    page = (
        page.replace(" · v{{VERSION}}", "")
        .replace("{{SOURCE}}", "LICENSE.txt")
        .replace("Sources de cette version ↓", "Lire la licence ↗")
    )
    if "{{" in page:
        raise ValueError("Variable de vitrine non résolue")
    page = page.replace(
        "<!-- community -->", '<a href="/membres/">Observatoire ↗</a>'
    ).replace(
        'href="#calcul">Explorer le réseau', 'href="/membres/">Explorer le réseau'
    )
    dashboard = ROOT / "apps" / "web" / "dist" / "showcase"
    codes = {c.alpha_2: c.numeric for c in pycountry.countries}
    DIST.mkdir(exist_ok=True)
    with ZipFile(DIST / "ocn-vitrine.zip", "w", ZIP_DEFLATED) as archive:
        archive.writestr("index.html", page)
        archive.write(dashboard / "community.html", "membres/index.html")
        archive.writestr("membres/codes.json", json.dumps(codes))
        for asset in (dashboard / "assets").iterdir():
            if asset.suffix in {".css", ".js"} and not asset.is_symlink():
                archive.write(asset, "membres/assets/" + asset.name)
        for name in ("portal.css", "portal.js"):
            archive.write(SOURCE / name, name)
        for src, dst in (
            ("LICENSE", "LICENSE.txt"),
            ("CONTRIBUTING.md", "contribuer.txt"),
            ("SECURITY.md", "securite.txt"),
            ("docs/trois-pc.md", "guide.txt"),
            ("docs/modele-partage.md", "split.txt"),
        ):
            archive.write(ROOT / src, dst)


def build(release: bool, vercel: bool = False, coolify: bool = False) -> None:
    site = SITE
    hosted = vercel or coolify
    if hosted:
        prefix_name = "ocn-coolify-" if coolify else "ocn-vercel-"
        folder = Path(tempfile.mkdtemp(prefix=prefix_name, dir=DIST))
        if coolify:
            shutil.copyfile(
                ROOT / "apps" / "community" / "Dockerfile", folder / "Dockerfile"
            )
        site = folder / "portal"
        for name in ("community.py", "schema.sql"):
            shutil.copyfile(ROOT / "apps" / "community" / name, folder / name)
        shutil.copyfile(
            ROOT / "apps" / "community" / "vercel_entry.py", folder / "main.py"
        )
        shutil.copyfile(
            ROOT / "apps" / "community" / "requirements.txt",
            folder / "requirements.txt",
        )
        web = ROOT / "apps" / "web" / "community-dist"
        target = folder / "members"
        target.mkdir(parents=True)
        shutil.copyfile(web / "community.html", target / "community.html")
        (target / "assets").mkdir()
        for asset in (web / "assets").iterdir():
            if asset.suffix in {".css", ".js"} and not asset.is_symlink():
                shutil.copyfile(asset, target / "assets" / asset.name)
    script = (ROOT / "scripts/windows/installer.iss").read_text(encoding="utf-8")
    match = re.search(r'#define Version "(\d+\.\d+\.\d+)"', script)
    if not match:
        raise ValueError("Version de l'installateur manquante")
    version = match[1]
    with CLIENT.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    site.mkdir(parents=True, exist_ok=True)
    assets = DIST if release else site
    prefix = (
        f"https://github.com/OpenSource4Manufacturing/world-computing/releases/download/v{version}/"
        if release or hosted
        else "./"
    )
    if not release and not hosted:
        shutil.copyfile(CLIENT, site / CLIENT.name)
    elif (site / CLIENT.name).exists():
        raise ValueError("Créer la version Pages dans un dossier de sortie neuf")
    archive = assets / "OpenCompute-source.zip"
    sources(archive)
    with archive.open("rb") as stream:
        source_digest = hashlib.file_digest(stream, "sha256").hexdigest()
    (assets / "SHA256SUMS").write_text(
        f"{digest}  {CLIENT.name}\n{source_digest}  {archive.name}\n", encoding="ascii"
    )
    for name in ("portal.css", "portal.js"):
        shutil.copyfile(SOURCE / name, site / name)
    for src, dst in (
        ("LICENSE", "LICENSE.txt"),
        ("CONTRIBUTING.md", "contribuer.txt"),
        ("SECURITY.md", "securite.txt"),
        ("docs/trois-pc.md", "guide.txt"),
        ("docs/modele-partage.md", "split.txt"),
    ):
        shutil.copyfile(ROOT / src, site / dst)
    page = (SOURCE / "index.html").read_text(encoding="utf-8")
    values = {
        "SHA256": digest,
        "VERSION": version,
        "SIZE": str(round(CLIENT.stat().st_size / 1e6)),
        "SOURCE": ("./" if hosted else prefix) + archive.name,
        "DOWNLOAD": prefix + CLIENT.name,
    }
    (site / "index.html").write_text(
        re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], page), encoding="utf-8"
    )
    print(f"v{version}")
    if hosted:
        print(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--release", action="store_true")
    mode.add_argument("--vercel", action="store_true")
    mode.add_argument("--coolify", action="store_true")
    mode.add_argument("--showcase", action="store_true")
    options = parser.parse_args()
    if options.showcase:
        showcase()
    else:
        build(options.release, options.vercel, options.coolify)
