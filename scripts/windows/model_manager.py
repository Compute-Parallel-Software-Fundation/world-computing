"""Gestion interactive des modèles locaux, sans serveur de téléchargement entrant."""

import argparse
import hashlib
import shutil
import tempfile
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import psutil
from gguf_catalog import MODELS, Model
from station import Station, accelerators

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "station.json"
GIB = 2**30


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        host = target.hostname or ""
        if target.scheme != "https" or not (
            host == "huggingface.co" or host.endswith((".huggingface.co", ".hf.co"))
        ):
            raise ValueError("Redirection de téléchargement refusée")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def verify(path: Path, model: Model) -> None:
    if path.is_symlink() or not path.is_file() or path.stat().st_size != model.size:
        raise ValueError("Fichier absent, lien ou taille incorrecte")
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise ValueError("En-tête GGUF incorrect")
        stream.seek(0)
        if hashlib.file_digest(stream, "sha256").hexdigest() != model.digest:
            raise ValueError("Empreinte SHA-256 incorrecte")


def download(folder: Path, model: Model) -> None:
    url = model.url
    target = folder / model.filename
    if target.exists() or target.is_symlink():
        raise FileExistsError("Fichier déjà présent, aucun remplacement")
    if shutil.disk_usage(folder).free < model.size + 128 * 2**20:
        raise OSError("Espace disque insuffisant")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        partial = Path(temp) / "model.part"
        total = 0
        with (
            build_opener(SecureRedirect()).open(Request(url), timeout=60) as response,
            partial.open("xb") as output,
        ):
            while chunk := response.read(2**20):
                total += len(chunk)
                if total > model.size:
                    raise ValueError("Téléchargement trop volumineux")
                output.write(chunk)
                print(
                    f"\rTéléchargement : {total / model.size:.1%}", end="", flush=True
                )
        print("\nVérification SHA-256…")
        verify(partial, model)
        # Sous Windows, rename refuse une destination créée pendant le transfert.
        partial.rename(target)


def recommend(models: list[Model], ram: int, vram: int) -> Model | None:
    return max(
        (m for m in models if m.size + 2 * GIB <= vram and m.size + 4 * GIB <= ram),
        key=lambda m: m.size,
        default=None,
    )


def manage(check: bool = False) -> None:
    original = PROFILE.read_bytes()
    station = Station.model_validate_json(original)
    if station.model is None:
        raise ValueError("Ce rôle ne charge pas de modèle local.")
    folder = station.model.parent
    print(f"Gestionnaire OCN · prochain démarrage : {station.model}")
    if check:
        current = next(
            (
                m
                for m in MODELS
                if m.filename.casefold() == station.model.name.casefold()
            ),
            None,
        )
        if current is None:
            raise ValueError("Modèle hors catalogue, aucune empreinte de référence")
        verify(station.model, current)
        print("GGUF vérifié :", current.digest)
        return
    ram = psutil.virtual_memory().available
    free = max((mib for _, _, mib, _ in accelerators(ROOT)), default=0) * 2**20
    print(
        f"RAM disponible : {ram / GIB:.1f} Gio · mémoire GPU libre maximale : {free / GIB:.1f} Gio"
    )
    print(
        "Budgets indicatifs RAM / GPU, modèle actuel encore chargé. Présence ≠ vérification."
    )
    models = [m for m in MODELS if m.revision or (folder / m.filename).is_file()]
    best = recommend(models, ram, free)
    for i, model in enumerate(models, 1):
        status = "présent" if (folder / model.filename).is_file() else "à télécharger"
        print(
            f"{i}. {model.name} · {model.size / GIB:.2f} Gio · {status} · RAM {model.size / GIB + 4:.1f} / GPU {model.size / GIB + 2:.1f} Gio"
        )
    print(
        "Suggestion :", best.name if best else "aucune avec la mémoire libre actuelle"
    )
    choice = input("Numéro à vérifier ou télécharger (Entrée : quitter) : ").strip()
    if not choice:
        return
    if choice not in {str(i) for i in range(1, len(models) + 1)}:
        raise ValueError("Numéro de modèle invalide")
    selected = models[int(choice) - 1]
    path = folder / selected.filename
    print("Référence SHA-256 :", selected.digest)
    if not path.exists():
        print(f"{selected.url}\nDestination : {path} · {selected.size / GIB:.2f} Gio")
        if input("Télécharger depuis Hugging Face ? Tapez OUI : ").strip() != "OUI":
            return
        download(folder, selected)
    else:
        verify(path, selected)
    print("Taille, format et empreinte vérifiés.")
    if (
        path == station.model
        or input(
            f"Utiliser {selected.name} au prochain démarrage ? Tapez OUI : "
        ).strip()
        != "OUI"
    ):
        return
    if PROFILE.read_bytes() != original:
        raise RuntimeError("Profil modifié entre-temps. Relancez le gestionnaire.")
    station.model = path
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        updated = Path(temp) / "station.json"
        updated.write_text(station.model_dump_json(), encoding="utf-8")
        updated.replace(PROFILE)
    print("Modèle sélectionné. Redémarrez OCN après vos calculs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        manage(args.check)
    except (ValueError, RuntimeError, OSError, HTTPException) as error:
        print(f"Échec : {error}")
        if not args.check:
            input("Entrée pour fermer.")
        raise SystemExit(1) from error
    if not args.check:
        input("Entrée pour fermer.")
