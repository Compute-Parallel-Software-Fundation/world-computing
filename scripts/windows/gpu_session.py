"""Disponibilité simulée et historique énergétique local, sans calcul GPU."""

import argparse
import sqlite3
import subprocess
import threading
import time
from contextlib import closing
from datetime import datetime
from http.client import HTTPException
from typing import Any

import win32api
from cloud_agent import DIRECTORY, device, send
from gpu_probe import gpu_inventory
from launch import private_directory, tray_commands


def in_window(hour: int, policy: argparse.Namespace) -> bool:
    return (hour - policy.start) % 24 < (policy.end - policy.start) % 24


def availability(
    card: dict[str, Any] | None, hour: int, idle_ms: int, policy: argparse.Namespace
) -> tuple[int, str]:
    if not in_window(hour, policy):
        return 0, "Hors plage horaire"
    if idle_ms < policy.idle * 60000:
        return 0, "Activité récente"
    if not card:
        return 0, "Une carte NVIDIA requise"
    for key, limit, label in (
        ("temperature_c", policy.temp, "Température"),
        ("power_w", policy.power, "Puissance"),
        ("usage_percent", 50, "Charge GPU"),
    ):
        value = card.get(key)
        if value is None or not 0 <= value < limit:
            return 0, f"{label} : seuil atteint ou mesure absente"
    free = card.get("free_mib")
    if type(free) is not int or free < policy.reserve * 1024 + 1024:
        return 0, "VRAM insuffisante après réserve"
    offered = free - policy.reserve * 1024
    return offered, f"Simulation disponible · {offered} Mio"


def record(
    db: sqlite3.Connection,
    now: float,
    watts: float | None,
    previous: tuple[float, float] | None,
) -> float:
    with db:
        db.execute("DELETE FROM energy WHERE at <= ? OR at > ?", (now - 86400, now))
        if previous and watts is not None:
            elapsed = now - previous[0]
            if 0 < elapsed <= 45:
                wh = (previous[1] + watts) * elapsed / 7200
                db.execute("INSERT INTO energy VALUES (?, ?)", (now, wh))
        return float(db.execute("SELECT coalesce(sum(wh),0) FROM energy").fetchone()[0])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--share", action="store_true")
    parser.add_argument("--history", action="store_true")
    for name, low, high, default in (
        ("start", 0, 23, 22),
        ("end", 0, 23, 7),
        ("idle", 1, 120, 5),
        ("reserve", 1, 128, 4),
        ("temp", 40, 75, 70),
        ("power", 10, 75, 60),
        ("cents", 0, 999, 25),
    ):
        parser.add_argument(
            f"--{name}", type=int, choices=range(low, high + 1), default=default
        )
    policy = parser.parse_args()
    if policy.start == policy.end:
        parser.error("Heures identiques interdites")
    private_directory(DIRECTORY)
    with closing(sqlite3.connect(DIRECTORY / "gpu-energy.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS energy(at REAL, wh REAL)")
        if policy.history:
            total = record(db, time.time(), None, None)
            print(f"Carte entière · 24 h mesurées : {total:.3f} Wh")
            for hour, wh in db.execute(
                "SELECT strftime('%d/%m %H h',at,'unixepoch','localtime'),sum(wh) "
                "FROM energy GROUP BY 1 ORDER BY min(at)"
            ):
                print(f"{hour} : {wh:.3f} Wh")
            return
        stop = threading.Event()
        threading.Thread(
            target=tray_commands, args=(stop, threading.Event()), daemon=True
        ).start()
        token = device() if policy.share else None
        previous = None
        while not stop.is_set():
            cards = gpu_inventory()
            card = cards[0] if len(cards) == 1 else None
            now = time.time()
            power = card.get("power_w") if card else None
            watts = (
                float(power)
                if isinstance(power, (int, float)) and 0 <= power <= 5000
                else None
            )
            wh = record(db, now, watts, previous)
            previous = (now, watts) if watts is not None else None
            last_input = win32api.GetLastInputInfo()
            idle_ms = (win32api.GetTickCount() - last_input) & 0xFFFFFFFF
            offered, reason = availability(card, datetime.now().hour, idle_ms, policy)
            if stop.is_set():
                break
            print(
                f"{reason} · 24 h : {wh:.2f} Wh ≈ {wh * policy.cents / 100000:.4f} €",
                flush=True,
            )
            if token:
                send(token, {"gpuSession": {"offered": offered, "wh": round(wh, 4)}})
            stop.wait(20)


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        sqlite3.Error,
        subprocess.SubprocessError,
        HTTPException,
        ValueError,
        win32api.error,
    ) as error:
        raise SystemExit(f"Session GPU interrompue : {error}") from None
