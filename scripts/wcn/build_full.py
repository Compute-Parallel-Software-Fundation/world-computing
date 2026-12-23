"""Build the independent Full installer from the approved WCN client."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "dist" / "wcn"
sys.path.insert(0, str(HERE.parent / "windows"))
from runtime import RELEASE, download

LIGHT = OUT / "WCN-2.5.0-x64.exe"
FULL = OUT / "WCN-Full-2.9.0-preview.2-x64.exe"
PORTABLE = OUT / "WCN-Portable-2.9.0-preview.2-x64.zip"
LIGHT_HASH = "e14c522e8f190c9053863597af1bc6a856713d55ba509f142d394dd812bf7a7f"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage(folder: Path) -> None:
    app = folder / "WCN.exe"
    compiler = (
        Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    key = HERE.parents[1] / "apps/web/network/.env.local"
    config = key.read_text("utf-8-sig")
    match = next(
        (
            line.split("=", 1)[1]
            for line in config.splitlines()
            if line.startswith("VITE_SUPABASE_PUBLISHABLE_KEY=")
        ),
        "",
    )
    if not match.startswith("sb_publishable_"):
        raise ValueError("Clé publique WCN requise")
    publishable = folder / "publishable.txt"
    publishable.write_text(match, encoding="ascii")
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/target:exe",
            "/platform:x64",
            "/optimize+",
            "/codepage:65001",
            f"/win32icon:{HERE / 'wcn.ico'}",
            f"/out:{app}",
            f"/resource:{publishable},publishable",
            f"/resource:{HERE / 'dashboard.html'},dashboard",
            "/reference:System.Management.dll",
            "/reference:System.Windows.Forms.dll",
            "/reference:System.Drawing.dll",
            "/reference:System.Security.dll",
            HERE / "Client.cs",
            HERE / "Tray.cs",
            HERE / "Gpu.cs",
        ],
        check=True,
    )
    python = folder / "python"
    with zipfile.ZipFile(
        download(
            "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip",
            "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964",
        )
    ) as archive:
        archive.extractall(python)
    with zipfile.ZipFile(
        download(
            "https://files.pythonhosted.org/packages/57/99/0571bb13baed5596b7b941254a51ed1bb70fa81e6f8d2bac25b104a84aa3/msvc_runtime-14.51.36231-cp314-cp314-win_amd64.whl",
            "55a017355394fa78f87dbab6967cf2131398671ca0a77f8c97dadfc6c6f3de38",
        )
    ) as archive:
        for name, target in (
            (".data/data/msvcp140.dll", "msvcp140.dll"),
            (".dist-info/licenses/LICENSE", "LICENSE-msvc-runtime"),
        ):
            (python / target).write_bytes(
                archive.read(next(n for n in archive.namelist() if n.endswith(name)))
            )
    shutil.copyfile(
        download(
            "https://raw.githubusercontent.com/ggml-org/llama.cpp/b13562/LICENSE",
            "94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d",
        ),
        folder / "LICENSE-llama.cpp",
    )
    for backend, name, sha in (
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
        dest = folder / backend
        dest.mkdir(exist_ok=True)
        with zipfile.ZipFile(download(RELEASE + name, sha)) as archive:
            for entry in archive.infolist():
                file = Path(entry.filename).name
                if (
                    file.startswith("LICENSE")
                    or file
                    in (
                        "llama-completion.exe",
                        "llama-completion-impl.dll",
                        "llama-server.exe",
                        "llama-server-impl.dll",
                    )
                    or (
                        file.endswith(".dll")
                        and "-impl" not in file
                        and file != "ggml-rpc.dll"
                    )
                ):
                    with (
                        archive.open(entry) as source,
                        (dest / file).open("wb") as output,
                    ):
                        shutil.copyfileobj(source, output)
    stage_portal(folder)
    check_runtime(folder, python)


def stage_portal(folder: Path) -> None:
    for name in (
        "portal.py",
        "jobs.py",
        "attachments.py",
        "science.py",
        "science_ssh.py",
        "wcn_notebook.py",
        "notebook_portal.py",
        "portal.html",
        "portal.js",
        "portal.css",
        "launch_client.py",
    ):
        shutil.copyfile(HERE / name, folder / name)
    shutil.copyfile(
        HERE.parents[1] / "apps/api/gguf_catalog.py", folder / "gguf_catalog.py"
    )
    shutil.copyfile(HERE.parents[1] / "apps/web/network/cpsf.svg", folder / "cpsf.svg")
    shutil.copyfile(HERE / "wcn.ico", folder / "wcn.ico")
    notebooks = folder / "notebooks"
    notebooks.mkdir()
    for name in ("wcn_monte_carlo.ipynb", "requirements.txt", "LISEZMOI.txt"):
        shutil.copyfile(HERE.parents[1] / "notebooks" / name, notebooks / name)
    with zipfile.ZipFile(
        download(
            "https://files.pythonhosted.org/packages/22/9e/d1dfa9f3fe72390050fff365c34137aab93f9d46771046fdd33ba0281ada/pypdf-7.4.2-py3-none-any.whl",
            "50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7",
        )
    ) as archive:
        for name in archive.namelist():
            if name.startswith("pypdf/") and not name.endswith("/"):
                archive.extract(name, folder)
        license_name = next(
            name
            for name in archive.namelist()
            if name.endswith(".dist-info/licenses/LICENSE")
        )
        (folder / "LICENSE-pypdf").write_bytes(archive.read(license_name))


def check_runtime(folder: Path, python: Path) -> None:
    subprocess.run(
        [python / "python.exe", "-I", "-B", folder / "portal.py", "--check"], check=True
    )
    for backend in ("cuda", "vulkan"):
        dest = folder / backend
        for dll in python.glob("*140*.dll"):
            shutil.copyfile(dll, dest / dll.name)
        result = subprocess.run(
            [dest / "llama-completion.exe", "--help"],
            cwd=dest,
            capture_output=True,
            check=True,
        )
        if b"--offline" not in result.stdout + result.stderr:
            raise RuntimeError(f"{backend}: mode hors ligne indisponible")
        subprocess.run(
            [dest / "llama-server.exe", "--help"],
            cwd=dest,
            capture_output=True,
            check=True,
        )
        print(backend, "OK", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--portable", action="store_true")
    args = parser.parse_args()
    target = PORTABLE if args.portable else FULL
    if target.exists():
        raise FileExistsError(target)
    if digest(LIGHT) != LIGHT_HASH:
        raise ValueError("Installateur léger non conforme")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        stage(Path(tmp))
        if args.portable:
            folder = Path(tmp)
            with zipfile.ZipFile(
                PORTABLE, "x", zipfile.ZIP_DEFLATED, compresslevel=3
            ) as archive:
                for path in folder.rglob("*"):
                    if path.is_file() and "__pycache__" not in path.parts:
                        archive.write(
                            path, Path(PORTABLE.stem) / path.relative_to(folder)
                        )
                for name in ("local_ai.py", "Portable.txt"):
                    archive.write(HERE / name, Path(PORTABLE.stem) / name)
                archive.writestr(
                    f"{PORTABLE.stem}/Portail.cmd",
                    '@start "" "%~dp0python\\pythonw.exe" -I portal.py\r\n',
                )
                archive.writestr(
                    f"{PORTABLE.stem}/Notebook.cmd",
                    '@echo off\r\ncd /d "%~dp0"\r\n"%~dp0python\\python.exe" -I "%~dp0notebook_portal.py" %*\r\npause\r\n',
                )
        else:
            compiler = (
                Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 6/ISCC.exe"
            )
            subprocess.run(
                [compiler, "/Q", f"/DRuntime={tmp}", HERE / "full.iss"], check=True
            )
    if digest(LIGHT) != LIGHT_HASH:
        raise ValueError("Installateur léger modifié")
    print(target, target.stat().st_size, digest(target))


if __name__ == "__main__":
    main()
