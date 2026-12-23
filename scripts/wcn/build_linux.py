"""Build the Linux preview with embedded Python and local inference."""

import argparse
import io
import re
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

from build_full import RELEASE, digest, download, stage_portal

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAME = "WCN-Linux-2.9.0-preview.2-x64"
RUNTIMES = (
    (
        "python",
        "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.14.11%2B20261215-x86_64-unknown-linux-gnu-install_only.tar.gz",
        "a4077fcbc4043af06bde0e6739bacc660dcbacb52d39d0f69287031f6113d018",
    ),
    (
        "cuda",
        RELEASE + "llama-b13562-bin-ubuntu-cuda-13.5-x64.tar.gz",
        "1049be8abc0d293ffc371497416c1fb72cd8c999afc22a26d496e449039734f5",
    ),
    (
        "cuda",
        RELEASE + "cudart-llama-b13562-bin-ubuntu-cuda-13.5-x64.tar.gz",
        "57e9ec7cc215ca9fd9745395f1906a57803f65842eecb7cd6f5402f915f64265",
    ),
    (
        "vulkan",
        RELEASE + "llama-b13562-bin-ubuntu-vulkan-x64.tar.gz",
        "ac36b0bd1241a13bc25b55c9c0cbd86c06ad1a62c9e0b2fb97bb2c2fbdd8fe99",
    ),
)


def add_runtime(archive, backend, path):
    with tarfile.open(path, "r|gz") as source:
        for member in source:
            relative = PurePosixPath(member.name)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(member.name)
            if member.isdir():
                continue
            if backend != "python":
                name = relative.name
                if not (
                    name.startswith("LICENSE")
                    or name
                    in (
                        "llama-server",
                        "llama-completion",
                        "libllama-server-impl.so",
                        "libllama-completion-impl.so",
                    )
                    or (
                        ".so" in name and "-impl" not in name and "ggml-rpc" not in name
                    )
                ):
                    continue
                relative = PurePosixPath(backend, name)
            if not (member.isfile() or member.issym()) or member.linkname.startswith(
                "/"
            ):
                raise ValueError(member.name)
            data = source.extractfile(member) if member.isfile() else None
            member.name = f"{NAME}/{relative}"
            member.mode &= 0o755
            archive.addfile(member, data)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sources", action="store_true", help="Kit Raspberry sans runtime natif."
    )
    args = parser.parse_args()
    archive_name = "WCN-Raspberry-2.9.0-preview.2-sources" if args.sources else NAME
    config = (ROOT / "apps/web/network/.env.local").read_text("utf-8-sig")
    match = re.search(
        r"^VITE_SUPABASE_PUBLISHABLE_KEY=(sb_publishable_[\w-]+)$", config, re.MULTILINE
    )
    if not match:
        raise ValueError("Clé publique WCN requise.")
    target = ROOT / "dist/wcn" / f"{archive_name}.tar.gz"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        folder = Path(temp)
        stage_portal(folder)
        names = (
            "portal.py",
            "jobs.py",
            "attachments.py",
            "science.py",
            "science_ssh.py",
            "wcn_notebook.py",
            "notebook_portal.py",
            "LICENSE-pypdf",
            "portal.html",
            "portal.js",
            "portal.css",
            "gguf_catalog.py",
            "cpsf.svg",
        )
        files = {name: (folder / name).read_text("utf-8") for name in names}
        for included in ("pypdf", "notebooks"):
            files.update(
                {
                    path.relative_to(folder).as_posix(): path.read_text("utf-8")
                    for path in (folder / included).rglob("*")
                    if path.is_file()
                }
            )
        files["publishable.txt"] = match[1]
        for name in ("wcn.py", "LISEZMOI.txt"):
            files[name] = (HERE / "linux" / name).read_text("utf-8")
        files["portail"] = (
            '#!/bin/sh\ncd "$(dirname "$0")" || exit 1\nexec ./python/bin/python3 -I portal.py\n'
        )
        files["notebook-agent"] = (
            '#!/bin/sh\ncd "$(dirname "$0")" || exit 1\nexec ./python/bin/python3 -I notebook_portal.py "$@"\n'
        )
        if args.sources:
            files["LISEZMOI.txt"] = (HERE / "linux" / "RASPBERRY.txt").read_text(
                "utf-8"
            )
            files["LICENSE"] = (ROOT / "LICENSE").read_text("utf-8")
            for launcher, module in (
                ("portail", "portal.py"),
                ("notebook-agent", "notebook_portal.py"),
            ):
                files[launcher] = (
                    '#!/bin/sh\nset -eu\ncd "$(dirname "$0")"\n'
                    'python="${WCN_PYTHON:-python3}"\n'
                    '"$python" -c \'import sys; sys.exit("Python 3.12+ requis : definir WCN_PYTHON, sans remplacer le Python systeme.") if sys.version_info < (3,12) else None\'\n'
                    f'exec "$python" -I {module} "$@"\n'
                )
        with tarfile.open(folder / target.name, "w:gz", compresslevel=3) as archive:
            for name, text in files.items():
                data = text.encode("utf-8")
                info = tarfile.TarInfo(f"{archive_name}/{name}")
                info.mode = (
                    0o755 if name in ("wcn.py", "portail", "notebook-agent") else 0o644
                )
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
            if not args.sources:
                for backend, url, expected in RUNTIMES:
                    add_runtime(archive, backend, download(url, expected))
        (folder / target.name).rename(target)
    print(target, target.stat().st_size, digest(target))


if __name__ == "__main__":
    main()
