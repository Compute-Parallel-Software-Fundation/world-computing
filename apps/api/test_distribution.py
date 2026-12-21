import asyncio
import time
from unittest.mock import create_autospec
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

import distribution
from distribution import Dispatcher, Job, Peer, Performance
from inference import Answer, LocalPrompt, Prompt, Turn, messages
from telemetry import Sample


def test_local_history_keeps_complete_recent_pairs_only() -> None:
    older = Turn(question="ancien", reply="é" * 1400)
    latest = Turn(question="question", reply="réponse")
    assert messages(LocalPrompt(prompt="suite", history=[older, latest])) == [
        {"role": "user", "content": "question"},
        {"role": "assistant", "content": "réponse"},
        {"role": "user", "content": "suite"},
    ]
    assert messages(Prompt(prompt="seul")) == [{"role": "user", "content": "seul"}]


def test_zone_constrains_retry_and_ranking(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        pool = Dispatcher("d" * 64)
        samples = {}
        calls = []
        for name, zone in (("outside", "BE"), ("slow", "FR"), ("fast", "FR")):
            writer = create_autospec(asyncio.StreamWriter, instance=True)
            writer.is_closing.return_value = False
            identity = uuid4()
            pool.peers[name] = Peer(writer, time.monotonic(), identity=identity)
            samples[identity] = Sample(
                cpu="CPU",
                cores=4,
                cpu_percent=10,
                ram_mib=4096,
                available_mib=2048,
                disk_free_mib=4096,
                latency_ms=25,
                gpu="GPU",
                vram_total_mib=8192,
                vram_free_mib=4096,
                zone=zone,
            )
        pool.metrics["fast"] = Performance(successes=8, speed=32)
        pool.metrics["slow"] = Performance(failures=3, speed=3)

        async def readings() -> dict[UUID, Sample]:
            return samples

        async def fail(writer: asyncio.StreamWriter, payload: bytes) -> None:
            assert b"zone" not in payload
            calls.append(next(n for n, p in pool.peers.items() if p.writer is writer))
            raise ConnectionResetError

        monkeypatch.setattr(distribution, "write_frame", fail)
        with pytest.raises(HTTPException) as failed:
            await pool.dispatch(Prompt(prompt="Test"), zone="FR", readings=readings)
        assert failed.value.status_code == 502
        assert calls == ["fast", "slow"]
        with pytest.raises(HTTPException) as absent:
            await pool.dispatch(Prompt(prompt="Test"), zone="CH", readings=readings)
        assert absent.value.status_code == 503
        assert len(calls) == 2

    asyncio.run(scenario())


def test_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        pool = Dispatcher("a" * 64)
        calls: list[tuple[str, Job]] = []
        writers = {}
        for name in ("a", "b", "c"):
            writer = create_autospec(asyncio.StreamWriter, instance=True)
            writer.is_closing.return_value = False
            writers[writer] = name
            pool.peers[name] = Peer(writer, time.monotonic())
        answer = Answer(
            text="OK", tokens=1, latency_ms=10, tokens_per_second=None, truncated=False
        )

        async def send(writer: asyncio.StreamWriter, payload: bytes) -> None:
            name = writers[writer]
            calls.append((name, Job.model_validate_json(payload)))
            assert name not in pool.available()
            pending = pool.peers[name].pending
            assert pending is not None
            if name == "a":
                raise ConnectionResetError
            pending.set_result(answer)

        monkeypatch.setattr(distribution, "write_frame", send)
        result = await pool.dispatch(Prompt(prompt="Question"))
        assert (result.agent, result.attempts, result.text) == ("b", 2, "OK")
        assert [name for name, _ in calls] == ["a", "b"]
        assert calls[0][1].request == calls[1][1].request
        assert calls[0][1].attempt != calls[1][1].attempt
        assert (await pool.dispatch(Prompt(prompt="Autre"))).agent == "c"

    asyncio.run(scenario())


def test_lease_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        pool = Dispatcher("b" * 64)
        with pytest.raises(HTTPException) as empty:
            await pool.dispatch(Prompt(prompt="Test"))
        assert empty.value.status_code == 503
        writers = {}
        for name in ("a", "b", "c"):
            writer = create_autospec(asyncio.StreamWriter, instance=True)
            writer.is_closing.return_value = False
            writers[name] = writer
            pool.peers[name] = Peer(writer, time.monotonic())
        monkeypatch.setattr(distribution, "LEASE", 0.01)
        with pytest.raises(HTTPException) as failed:
            await pool.dispatch(Prompt(prompt="Test"))
        assert failed.value.status_code == 502
        for name in ("a", "b"):
            writers[name].close.assert_called_once()
        writers["c"].write.assert_not_called()

    asyncio.run(scenario())
