import hashlib
import shutil
import struct
import threading
from pathlib import Path

import pytest
from gpu_lab import verify, worker


def test_pair_transport_and_reassembly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import gpu_pair as pair

    host = "127.0.0.1"
    server, agent = tmp_path / "a", tmp_path / "b"
    pair.identity(server, "server", host)
    pair.identity(agent, "agent", host)
    shutil.copyfile(server / "server.crt", agent / "server.crt")
    shutil.copyfile(agent / "agent.crt", server / "beta.crt")
    halves = [
        b"".join(
            struct.pack("<f", 512 * (1 + r % 7) * (1 + c % 5))
            for c in range(512)
            for r in range(start, start + 256)
        )
        for start in (0, 256)
    ]
    matrix = pair.assemble(*halves)
    assert (
        hashlib.sha256(matrix).hexdigest()
        == "b1facd1e0de99fda6a6375283b7f529737f8ad7d8ff3a58dc15020accc0dc3b2"
    )
    with pytest.raises(ValueError):
        pair.assemble(halves[1], halves[0])
    with pytest.raises(ValueError):
        pair.assemble(halves[0], halves[1][:-1])
    with pytest.raises(ValueError):
        pair.check_address("0.0.0.0")
    ready = threading.Event()
    original = pair.socket.socket.listen

    def listen(sock: pair.socket.socket, backlog: int) -> None:
        original(sock, backlog)
        monkeypatch.setattr(pair, "PORT", sock.getsockname()[1])
        ready.set()

    monkeypatch.setattr(pair, "PORT", 0)
    monkeypatch.setattr(pair.socket.socket, "listen", listen)
    monkeypatch.setattr(pair, "prepare", lambda vendor, half: lambda: halves[half])
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(pair.coordinate, host, server, "intel")
        assert ready.wait(5)
        pair.join(host, agent, "intel")
        future.result(timeout=10)


def test_two_halves_are_bound_to_session_and_position() -> None:
    run = "a" * 32
    first, second = (worker(run, half, True) for half in (0, 1))
    verify(run, [first, second], True)
    for reports in (
        [first],
        [second, first],
        [first, first],
        [first, second | {"run": "b" * 32}],
    ):
        with pytest.raises(ValueError):
            verify(run, reports, True)
    with pytest.raises(ValueError):
        verify(run, [first, second], False)
    second["hashes"][1] = first["hashes"][1]
    with pytest.raises(ValueError):
        verify(run, [first, second], True)


def test_cuda_report_requires_bounded_numeric_measurements() -> None:
    run = "b" * 32
    metrics = {"ms": 10, "watts": 20, "joules": 25}
    reports = [
        worker(run, half, True) | {"mode": "cuda", "metrics": metrics}
        for half in (0, 1)
    ]
    verify(run, reports, False)
    for value in (True, float("nan"), 76, -1):
        reports[1]["metrics"] = metrics | {"watts": value}
        with pytest.raises(ValueError):
            verify(run, reports, False)
