"""Assemble les composants hors ligne dans un dossier de compilation neuf."""

import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1] / "dist" / "downloads"
RELEASE = "https://github.com/ggml-org/llama.cpp/releases/download/b13562/"


def download(url: str, digest: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / url.rsplit("/", 1)[1]
    if not target.exists():
        print("Téléchargement :", target.name, flush=True)
        partial = target.with_suffix(".part")
        urllib.request.urlretrieve(url, partial)
        partial.replace(target)
    with target.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Empreinte incorrecte : {target}")
    return target


def assemble(dest: Path) -> None:
    runtime = dest / "python"
    runtime.mkdir(parents=True)
    archive = download(
        "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip",
        "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964",
    )
    with zipfile.ZipFile(archive) as package:
        package.extractall(runtime)
    crt = download(
        "https://files.pythonhosted.org/packages/57/99/0571bb13baed5596b7b941254a51ed1bb70fa81e6f8d2bac25b104a84aa3/msvc_runtime-14.51.36231-cp314-cp314-win_amd64.whl",
        "55a017355394fa78f87dbab6967cf2131398671ca0a77f8c97dadfc6c6f3de38",
    )
    with zipfile.ZipFile(crt) as package:
        for member in package.namelist():
            if member.endswith(".data/data/msvcp140.dll"):
                (runtime / "msvcp140.dll").write_bytes(package.read(member))
            elif member.endswith(".dist-info/licenses/LICENSE"):
                (runtime / "LICENSE-msvc-runtime").write_bytes(package.read(member))
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--link-mode=copy",
            "--only-binary",
            ":all:",
            "--python",
            runtime / "python.exe",
            "--target",
            runtime / "Lib" / "site-packages",
            "-r",
            HERE / "requirements.txt",
        ],
        check=True,
    )
    (runtime / "python314._pth").write_text(
        "python314.zip\n.\n../apps/api\n../apps/node-agent\n../scripts/windows\n../scripts\nimport site\n",
        encoding="ascii",
    )
    for backend, name, digest in (
        (
            "cuda",
            "llama-b13562-bin-win-cuda-13.5-x64.zip",
            "38c182fd3c3708a339a95328e4d303a041be77928f553689c6ad6d82289a4c50",
        ),
        (
            "cuda",
            "cudart-llama-bin-win-cuda-13.5-x64.zip",
            "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba",
        ),
        (
            "vulkan",
            "llama-b13562-bin-win-vulkan-x64.zip",
            "5580b4be48f0246fcf0a02d63666f9916921253b6552f68f8cfed8d0d8d0d07e",
        ),
    ):
        folder = dest / backend
        folder.mkdir(exist_ok=True)
        with zipfile.ZipFile(download(RELEASE + name, digest)) as package:
            for entry in package.infolist():
                file = Path(entry.filename).name
                if (
                    file == "llama-server.exe"
                    or file.startswith("LICENSE")
                    or (
                        file.endswith(".dll")
                        and ("-impl" not in file or file == "llama-server-impl.dll")
                    )
                ):
                    with (
                        package.open(entry) as source,
                        (folder / file).open("wb") as output,
                    ):
                        shutil.copyfileobj(source, output)
    shutil.copyfile(
        download(
            "https://raw.githubusercontent.com/ggml-org/llama.cpp/b13562/LICENSE",
            "94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d",
        ),
        dest / "LICENSE-llama.cpp",
    )
    subprocess.run(
        [
            runtime / "python.exe",
            "-B",
            "-c",
            "import win32job,win32crypt,psycopg,cryptography,psutil,uvicorn,alembic",
        ],
        check=True,
    )


if __name__ == "__main__":
    assemble(Path(sys.argv[1]))
