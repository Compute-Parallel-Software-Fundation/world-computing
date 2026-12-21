import hashlib
import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

import pytest
from invitation import approve
from station import Station, detect, identity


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
