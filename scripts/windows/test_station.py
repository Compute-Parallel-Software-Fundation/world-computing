import argparse
import hashlib
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

import pytest
from invitation import approve
from station import Station, detect, identity


@pytest.mark.skipif(sys.platform != "win32", reason="Session Windows")
def test_pilot_rejects_compute_and_unapproved_telemetry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import cloud_agent
    import launch

    monkeypatch.setattr(launch, "PILOT", True)
    with pytest.raises(ValueError, match="observatoire"):
        launch.configure("coordinator", "", str(tmp_path / "model.gguf"))
    monkeypatch.setattr(cloud_agent, "PILOT", True)
    monkeypatch.setattr(cloud_agent, "STATE", tmp_path)
    with (
        patch.object(cloud_agent, "device") as device,
        patch.object(cloud_agent, "send") as send,
    ):
        for mode in (None, "off", "tokens", "unexpected"):
            if mode:
                (tmp_path / "cloud-consent.txt").write_text(mode)
            monkeypatch.setattr(sys, "argv", ["cloud_agent.py", "tray"])
            with pytest.raises(SystemExit, match="2"):
                cloud_agent.main()
        (tmp_path / "cloud-consent.txt").write_text("hardware")
        monkeypatch.setattr(sys, "argv", ["cloud_agent.py", "once", "--tokens"])
        with pytest.raises(SystemExit, match="2"):
            cloud_agent.main()
        device.assert_not_called()
        send.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Session Windows")
def test_idle_gpu_no_reservation_until_idle() -> None:
    from uuid import uuid4

    import gpu_worker as worker

    gate = worker.IdleGate(22, 7)
    with (
        patch.object(worker, "datetime") as clock,
        patch.object(worker.win32api, "GetLastInputInfo", return_value=1),
        patch.object(worker.win32api, "GetTickCount", return_value=60000),
        patch.object(worker.time, "monotonic", side_effect=[0, 0, 120]),
        patch.object(worker.time, "sleep"),
        patch.object(worker, "engine") as engine,
        patch.object(worker, "exchange") as exchange,
    ):
        clock.now.return_value.hour = 23
        with pytest.raises(TimeoutError):
            worker.contribute("fixture", uuid4(), "auto", idle=gate)
        clock.now.return_value.hour = 7
        with pytest.raises(RuntimeError, match="Hors plage"):
            gate.check_input()
        engine.assert_not_called()
        exchange.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Session Windows")
@pytest.mark.parametrize("count", [1, 2])
def test_idle_gpu_stops_on_input_before_submit(count: int) -> None:
    from uuid import uuid4

    import gpu_worker as worker

    job = uuid4()
    card = {"temperature_c": 45, "power_w": 10, "usage_percent": 5, "free_mib": 5120}
    with (
        patch.object(worker, "datetime") as clock,
        patch.object(worker.win32api, "GetLastInputInfo", return_value=1) as last,
        patch.object(worker.win32api, "GetTickCount", return_value=60001),
        patch.object(worker.psutil, "cpu_percent", return_value=1),
        patch.object(worker.psutil, "virtual_memory") as ram,
        patch.object(worker, "gpu_inventory", return_value=[card]),
        patch.object(worker, "engine") as engine,
        patch.object(
            worker,
            "exchange",
            return_value={
                "state": "work",
                "reservations": [
                    {"index": i, "lease": str(uuid4())} for i in range(count)
                ],
            },
        ) as exchange,
    ):

        def compute(index):
            last.return_value = 60001
            return bytes(worker.SIZE // 4), 10

        engine.return_value.side_effect = compute
        clock.now.return_value.hour = 0
        ram.return_value.available = 2**30
        with pytest.raises(RuntimeError, match="Activité Windows"):
            worker.contribute("fixture", job, "auto", idle=worker.IdleGate(22, 7))
        engine.assert_called_once_with("nvidia", 64)
        engine.return_value.assert_called_once_with(0)
        exchange.assert_called_once_with(
            "fixture", {"job": str(job), "action": "reserve"}, gpu=True
        )


@pytest.mark.skipif(sys.platform != "win32", reason="Session Windows")
def test_auto_gpu_balances_only_the_requested_job() -> None:
    from uuid import uuid4

    import gpu_worker

    job = uuid4()
    blocks = []
    barrier = threading.Barrier(2, timeout=5)

    def runner(name, rows):
        def compute(index):
            if index in (0, 1):
                barrier.wait()
            return bytes(rows * 512 * 4), 10 if name == "nvidia" else 50

        return compute

    def exchange(token, command, *, gpu):
        assert gpu and command["job"] == str(job)
        if command["action"] == "reserve":
            assert len(blocks) < 8
            return {
                "state": "work",
                "reservations": [
                    {"index": len(blocks) + i, "lease": str(uuid4())} for i in range(4)
                ],
            }
        assert command["action"] == "submit" and len(command["blocks"]) == 4
        blocks.extend(item["accelerator"] for item in command["blocks"])
        return {"state": "accepted", "completed": len(blocks) == 8}

    with (
        patch("gpu_worker.compatible", return_value=[object()]),
        patch("gpu_worker.gpu_inventory", return_value=[]),
        patch("gpu_worker.check_card", return_value=10),
        patch("gpu_worker.engine", side_effect=runner),
        patch("gpu_worker.exchange", side_effect=exchange) as requests,
    ):
        gpu_worker.contribute("fixture", job, "auto")
    assert requests.call_count == 4
    assert blocks.count("nvidia") == 6 and blocks.count("intel") == 2


@pytest.mark.skipif(sys.platform != "win32", reason="Session Windows")
def test_auto_gpu_stops_at_deadline_without_claiming_again() -> None:
    from uuid import uuid4

    import gpu_worker

    with (
        patch("gpu_worker.compatible", return_value=[object()]),
        patch("gpu_worker.engine"),
        patch("gpu_worker.time.monotonic", side_effect=[0, 119, 120]),
        patch("gpu_worker.time.sleep"),
        patch("gpu_worker.exchange", return_value={"state": "waiting"}) as exchange,
        pytest.raises(TimeoutError),
    ):
        gpu_worker.contribute("fixture", uuid4(), "auto")
    exchange.assert_called_once()


@pytest.mark.skipif(sys.platform != "win32", reason="Session Windows")
def test_gpu_worker_one_explicit_half() -> None:
    import base64
    import zlib
    from uuid import uuid4

    import gpu_worker

    job, lease = uuid4(), str(uuid4())
    claim = {"state": "work", "index": 1, "lease": lease}
    result = {"state": "accepted", "completed": True}
    block = bytes(524288)
    with (
        patch("gpu_worker.exchange", side_effect=[claim, result]) as send,
        patch("gpu_worker.prepare", return_value=lambda: block) as prepare,
    ):
        gpu_worker.contribute("fixture", job, "intel")
        prepare.assert_called_once_with("intel", 1)
        assert send.call_count == 2
        assert all(call.kwargs["gpu"] for call in send.call_args_list)
        payload = send.call_args.args[1]
        assert payload["job"] == str(job) and payload["lease"] == lease
        assert zlib.decompress(base64.b64decode(payload["data"])) == block
    with (
        patch("gpu_worker.exchange", return_value={**claim, "index": True}),
        patch("gpu_worker.prepare") as prepare,
    ):
        with pytest.raises(ValueError, match="Réservation"):
            gpu_worker.contribute("fixture", job, "intel")
        prepare.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Session Windows")
def test_gpu_session_respects_idle_window_and_reserve() -> None:
    from gpu_session import availability

    policy = argparse.Namespace(start=22, end=7, idle=5, reserve=4, temp=70, power=60)
    card = {"temperature_c": 45, "power_w": 12, "usage_percent": 10, "free_mib": 5120}
    for hour in (22, 0, 6):
        assert availability(card, hour, 300000, policy)[0] == 1024
    for hour in (7, 21):
        assert availability(card, hour, 300000, policy)[0] == 0
    assert availability(card, 22, 299999, policy)[0] == 0
    for patch_card in (
        {"temperature_c": 70},
        {"power_w": 60},
        {"free_mib": 5119},
        {"usage_percent": 50},
        {"power_w": None},
    ):
        assert availability(card | patch_card, 22, 300000, policy)[0] == 0


@pytest.mark.skipif(sys.platform != "win32", reason="Session Windows")
def test_energy_ignores_gaps_and_expires() -> None:
    from gpu_session import record

    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE energy(at REAL, wh REAL)")
        assert record(db, 20, 30, (0, 10)) == pytest.approx(400 / 3600)
        assert record(db, 80, 100, (20, 30)) == pytest.approx(400 / 3600)
        assert record(db, 86420, None, None) == 0
    finally:
        db.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Diagnostic Windows")
def test_gpu_limits_reject_unknown_or_busy_cards() -> None:
    from gpu_probe import check_card

    card = {"temperature_c": 45, "power_w": 12, "usage_percent": 10, "free_mib": 1024}
    assert check_card([card]) == 12
    for key, value in (
        ("temperature_c", 75),
        ("power_w", 75),
        ("usage_percent", 50),
        ("free_mib", 1023),
    ):
        with pytest.raises(RuntimeError):
            check_card([{**card, key: value}])
    with pytest.raises(RuntimeError):
        check_card([{**card, "power_w": None}])
    with pytest.raises(RuntimeError):
        check_card([card, card])


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_cpu_worker_stops_after_target_job() -> None:
    from cpu_worker import contribute

    job = "12345678-1234-1234-1234-123456789abc"
    replies = [
        {"state": "work", "index": 0, "lease": job},
        {"state": "accepted", "delay": 1, "completed": True},
    ]
    with patch("cpu_worker.exchange", side_effect=replies) as exchange:
        contribute("fake", threading.Event(), job)
    assert exchange.call_count == 2
    assert exchange.call_args_list[0].args[1] == {"action": "claim", "job": job}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_cpu_worker_fixed_intervals() -> None:
    from cpu_worker import count_primes

    assert [count_primes(i) for i in range(4)] == [22044, 19494, 18700, 18260]
    for invalid in (-1, 4, True):
        with pytest.raises(ValueError):
            count_primes(invalid)


def test_observer_excludes_private_configuration(tmp_path: Path) -> None:
    Station(role="observer", host="", model=None)
    with pytest.raises(ValueError, match="Observatoire"):
        Station(role="observer", host="100.80.0.1", model=None)
    with pytest.raises(ValueError, match="Observatoire"):
        Station(role="observer", host="", model=tmp_path / "model.gguf")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (401, b'{"error":"pending"}', "En attente"),
        (403, b'{"error":"suspended"}', "suspendu"),
        (403, b'{"error":"revoked"}', "révoqué"),
        (401, b"invalid", "Accès refusé"),
    ],
)
def test_cloud_refusal(status: int, body: bytes, message: str) -> None:
    from cloud_agent import send

    with patch("cloud_agent.HTTPSConnection") as connection:
        response = connection.return_value.getresponse.return_value
        response.status = status
        response.read.return_value = body
        with pytest.raises(SystemExit, match=message):
            send("test", {})
        connection.return_value.close.assert_called_once()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_cloud_hardware_only_and_stop_before_send(tmp_path: Path) -> None:
    from cloud_agent import publish

    stop = threading.Event()
    sample = {
        "cpu_percent": 5,
        "ram_mib": 100,
        "available_mib": 50,
        "cards": [],
        "cpu": "private",
    }
    with (
        patch("cloud_agent.STOP", tmp_path / "stop"),
        patch("cloud_agent.inference") as inference,
        patch("cloud_agent.measure", return_value=sample) as measure,
        patch("cloud_agent.send") as send,
    ):
        publish("test", False, True, stop, True)
        inference.assert_not_called()
        send.assert_called_once_with(
            "test",
            {
                "cpu": 5,
                "ram": 100,
                "available": 50,
                "cards": [],
                "tokens": None,
                "runs": None,
                "speed": None,
            },
        )
        send.reset_mock()

        def stop_during_measure(**_: object) -> dict[str, object]:
            stop.set()
            return sample

        measure.side_effect = stop_during_measure
        publish("test", False, True, stop, True)
        send.assert_not_called()


def test_model_download_verifies_before_publish(tmp_path: Path) -> None:
    from io import BytesIO

    import model_manager as manager
    from gguf_catalog import Model, identify

    data = b"GGUFfixture"
    model = Model("Qwen3-test-Q4", len(data), hashlib.sha256(data).hexdigest(), "rev")
    target = tmp_path / model.filename
    with patch.object(manager, "build_opener") as opener:
        for invalid in (data[:-1], data + b"x", b"GGUFxxxxxxx", b"FAILfixture"):
            opener.return_value.open.return_value = BytesIO(invalid)
            with pytest.raises(ValueError):
                manager.download(tmp_path, model)
            assert not list(tmp_path.iterdir())
        opener.return_value.open.return_value = BytesIO(data)
        manager.download(tmp_path, model)
        with pytest.raises(FileExistsError):
            manager.download(tmp_path, model)
        assert target.read_bytes() == data
    with pytest.raises(ValueError):
        identify("QWEN3-14B-Q5_K_M.gguf", model.digest)


def test_model_consent_and_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import model_manager as manager
    from gguf_catalog import Model

    profile = tmp_path / "station.json"
    initial = Station(
        role="coordinator", host="", model=tmp_path / "other.gguf", zone="CH"
    )
    profile.write_text(initial.model_dump_json())
    model = Model("Qwen3-test-Q4", 4, hashlib.sha256(b"GGUF").hexdigest(), "rev")
    monkeypatch.setattr(manager, "MODELS", (model,))
    monkeypatch.setattr(manager, "PROFILE", profile)
    monkeypatch.setattr(manager, "ROOT", tmp_path)
    monkeypatch.setattr(manager, "accelerators", lambda _: [])
    with (
        patch("builtins.input", side_effect=["1", ""]),
        patch.object(manager, "download") as fetch,
    ):
        manager.manage()
        fetch.assert_not_called()
    (tmp_path / model.filename).write_bytes(b"GGUF")
    with patch("builtins.input", side_effect=["1", "non"]):
        manager.manage()
    assert Station.model_validate_json(profile.read_bytes()) == initial
    with patch("builtins.input", side_effect=["1", "OUI"]):
        manager.manage()
    assert Station.model_validate_json(profile.read_bytes()) == initial.model_copy(
        update={"model": tmp_path / model.filename}
    )
    assert manager.recommend([model], 5 * manager.GIB, 2 * manager.GIB) is None
    assert manager.recommend([model], 5 * manager.GIB, 3 * manager.GIB) == model


def test_vulkan_pair_budgets_shared_memory(tmp_path: Path) -> None:
    from station import vulkan_pair

    model = tmp_path / "weights.gguf"
    model.write_bytes(b"GGUF")
    server = tmp_path / "llama-server.exe"
    devices = [
        ("CUDA0", "NVIDIA", 14000, server),
        ("Vulkan1", "NVIDIA", 14000, server),
        ("Vulkan0", "Intel Graphics", 17000, server),
    ]
    with (
        patch("station.accelerators", return_value=devices),
        patch("station.psutil.virtual_memory") as memory,
    ):
        memory.return_value.available = 2048 * 2**20
        assert vulkan_pair(tmp_path, model) == (server, "Vulkan0,Vulkan1", "512,12464")
        memory.return_value.available -= 1
        with pytest.raises(RuntimeError, match="Mémoire"):
            vulkan_pair(tmp_path, model)
        devices.pop()
        with pytest.raises(RuntimeError, match="Deux périphériques"):
            vulkan_pair(tmp_path, model)


def test_telemetry_does_not_require_gpu_or_accept_a_model(tmp_path: Path) -> None:
    profile = Station(role="agent", host="100.80.0.1", model=None)
    with patch(
        "station.subprocess.run", return_value=subprocess.CompletedProcess([], 1)
    ):
        assert detect(tmp_path, profile.model) is None
    with pytest.raises(ValueError, match="sonde seule"):
        Station(role="agent", host=profile.host, model=tmp_path / "weights.gguf")
    with pytest.raises(ValueError, match="Tailscale"):
        Station(role="worker", host="192.168.1.1", model=tmp_path / "weights.gguf")


def test_vulkan_selected_without_cuda(tmp_path: Path) -> None:
    model = tmp_path / "model.gguf"
    model.write_bytes(b"GGUF")
    results = [
        subprocess.CompletedProcess([], 1),
        subprocess.CompletedProcess(
            [], 0, b"  Vulkan0: AMD Radeon (8192 MiB, 7100 MiB free)\n", b""
        ),
    ]
    with patch("station.subprocess.run", side_effect=results):
        assert detect(tmp_path, model) == (
            tmp_path / "vulkan" / "llama-server.exe",
            "Vulkan0",
        )


def test_server_certificate_bound_to_address(tmp_path: Path) -> None:
    identity(tmp_path, "server", "100.80.0.1")
    cert = tmp_path / "server.crt"
    original = cert.read_bytes()
    identity(tmp_path, "server", "100.80.0.1", renew=True)
    with pytest.raises(ValueError, match="Adresse"):
        identity(tmp_path, "server", "100.80.0.2")
    assert cert.read_bytes() == original


def test_private_invitation(tmp_path: Path) -> None:
    a, b = tmp_path / "A", tmp_path / "B"
    host = "100.80.0.1"
    identity(a, "server", host)
    identity(b, "agent", host)
    server, agent = a / "server.crt", b / "agent.crt"
    fingerprint = hashlib.sha256(server.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="Empreinte"):
        approve(b, "server", server, "0" * 64, host)
    with pytest.raises(ValueError, match="Adresse"):
        approve(b, "server", server, fingerprint, "100.80.0.2")
    with pytest.raises(ValueError, match="Rôle"):
        approve(a, "beta", server, fingerprint, None)
    approve(b, "server", server, fingerprint, host)
    approve(a, "beta", agent, hashlib.sha256(agent.read_bytes()).hexdigest(), None)
    assert (a / "beta.crt").read_bytes() == agent.read_bytes()
    with pytest.raises(FileExistsError):
        approve(b, "server", server, fingerprint, host)
