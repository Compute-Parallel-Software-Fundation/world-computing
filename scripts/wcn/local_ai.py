"""Launch a user-selected local GGUF with the bundled llama.cpp CLI."""

import subprocess
import sys
from pathlib import Path


def main() -> int:
    backend = input("Moteur (cuda / vulkan) : ").strip().lower()
    if backend not in ("cuda", "vulkan"):
        raise ValueError("Choisissez cuda ou vulkan.")
    model = Path(input("Chemin absolu du modèle GGUF : ").strip().strip('"'))
    if (
        not model.is_absolute()
        or model.drive.startswith("\\\\")
        or model.suffix.lower() != ".gguf"
        or not model.is_file()
    ):
        raise ValueError("Fichier GGUF local requis.")
    prompt = input("Votre question : ").strip()
    if not prompt:
        raise ValueError("Question vide.")
    folder = Path(__file__).resolve().parent / backend
    return subprocess.run(
        [
            folder / "llama-completion.exe",
            "--offline",
            "-m",
            model,
            "-p",
            prompt,
            "-n",
            "256",
        ],
        cwd=folder,
        check=False,
    ).returncode


if __name__ == "__main__":
    try:
        status = main()
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        status = 1
    input("\nEntrée pour fermer.")
    sys.exit(status)
