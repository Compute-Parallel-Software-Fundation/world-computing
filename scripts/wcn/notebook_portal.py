"""Experimental notebook API, separate from the installed portal and its models."""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from portal import Handler, Portal
from science import profile_lock
from science_ssh import SSHWorker


class NotebookHandler(Handler):
    def do_GET(self):
        self.send_error(404, "Notebook API: no web interface")


class NotebookPortal(Portal):
    def __init__(self, folder: Path, remote_worker: SSHWorker | None = None):
        super().__init__(jobs_path=folder / "jobs.sqlite3")
        self.science.remote_worker = remote_worker
        self.RequestHandlerClass = NotebookHandler

    def action(self, route, data):
        if route == "/quit":
            self.science.close()
            return {}
        if not route.startswith("/science/"):
            raise ValueError("Cette API est réservée aux simulations scientifiques.")
        return super().action(route, data)


def main():
    base = (
        Path(os.environ["LOCALAPPDATA"]) / "WorldComputingNetwork"
        if os.name == "nt"
        else Path.home() / ".local/share/wcn"
    )
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=base / "notebook")
    parser.add_argument(
        "--ssh-worker", type=Path, help="Configuration privée du worker SSH approuvé."
    )
    args = parser.parse_args()
    remote = SSHWorker.from_config(args.ssh_worker) if args.ssh_worker else None
    with profile_lock(args.data_dir), NotebookPortal(args.data_dir, remote) as server:
        marker = args.data_dir / "portal.url"
        value = f"{server.origin}/#{server.key}"
        marker.write_text(value, encoding="ascii")
        marker.chmod(0o600)
        try:
            print(f"Agent scientifique WCN expérimental : {server.origin}", flush=True)
            print(
                (
                    "Deux workers CPU : local et Raspberry via SSH."
                    if remote
                    else "Un PC, un worker CPU."
                )
                + " Aucun modèle chargé. Ctrl+C pour arrêter.",
                flush=True,
            )
            server.serve_forever()
        except KeyboardInterrupt:
            print("Arrêt de l'agent scientifique.")
        finally:
            if marker.read_text("ascii") == value:
                marker.unlink()


if __name__ == "__main__":
    main()
