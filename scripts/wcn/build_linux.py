"""Build a portable Linux CLI archive with only the public project key."""

import hashlib
import io
import re
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAME = "WCN-Linux-2.5.0-x64"


def main() -> None:
    config = (ROOT / "apps/web/network/.env.local").read_text("utf-8-sig")
    match = re.search(
        r"^VITE_SUPABASE_PUBLISHABLE_KEY=(sb_publishable_[\w-]+)$", config, re.MULTILINE
    )
    if not match:
        raise ValueError("Clé publique WCN requise.")
    target = ROOT / "dist/wcn" / f"{NAME}.tar.gz"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(target, "w:gz") as archive:
        for name in ("wcn.py", "LISEZMOI.txt", "publishable.txt"):
            text = (
                match[1]
                if name == "publishable.txt"
                else (HERE / "linux" / name).read_text("utf-8")
            )
            data = text.encode("utf-8")
            info = tarfile.TarInfo(f"{NAME}/{name}")
            info.mode = 0o755 if name == "wcn.py" else 0o644
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    print(
        target, target.stat().st_size, hashlib.sha256(target.read_bytes()).hexdigest()
    )


if __name__ == "__main__":
    main()
