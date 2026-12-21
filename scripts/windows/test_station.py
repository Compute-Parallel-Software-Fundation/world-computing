import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from station import Station, detect, identity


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
