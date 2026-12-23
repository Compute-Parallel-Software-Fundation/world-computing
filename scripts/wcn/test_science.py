import csv
import io
import json
import math
import random
import subprocess
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from notebook_portal import NotebookPortal, profile_lock
from science import BATCH_SIZE, KERNEL, MAX_SAMPLES, ScienceJobs, batch_seed, count_hits
from science_ssh import SSHWorker, compute_chunk, validate_chunk
from wcn_notebook import WCNClient, WCNError


class ScienceTests(unittest.TestCase):
    def test_launcher_imports_local_modules_in_isolated_python(self):
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                str(Path(__file__).with_name("notebook_portal.py")),
                "--help",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--data-dir", result.stdout)

    def test_kernel_reproducibility_and_independent_reference(self):
        for seed, index, size in [(2026, 0, 1000), (42, 3, 5000), (0, 1, 1200)]:
            generator = random.Random(batch_seed(seed, index))
            expected = sum(
                math.hypot(generator.random(), generator.random()) <= 1.0
                for _ in range(size)
            )
            self.assertEqual(count_hits(seed, index, size), expected)
            self.assertEqual(count_hits(seed, index, size), expected)
        self.assertNotEqual(batch_seed(42, 0), batch_seed(42, 1))

    def test_prepare_validates_bounds_and_never_starts_compute(self):
        with tempfile.TemporaryDirectory() as tmp:
            jobs = ScienceJobs(Path(tmp) / "science.sqlite3")
            for samples, seed in [
                (True, 0),
                (1000.0, 0),
                (999, 0),
                (MAX_SAMPLES + 1, 0),
                (1000, -1),
                (1000, 2**32),
                (1000, False),
            ]:
                with (
                    self.subTest(samples=samples, seed=seed),
                    self.assertRaises((ValueError, TypeError)),
                ):
                    jobs.prepare(samples, seed)
            job = jobs.prepare(MAX_SAMPLES, 2**32 - 1)
            self.assertIsNone(jobs.worker)
            self.assertEqual((job["state"], job["processed_samples"]), ("prepared", 0))
            self.assertIsNone(job["estimate"])
            for consent in [False, 1, "yes"]:
                with self.assertRaisesRegex(ValueError, "Confirmez"):
                    jobs.start(job["id"], consent)
            with self.assertRaisesRegex(ValueError, "existante"):
                jobs.prepare(1000, 0)
            self.assertEqual(jobs.stop(job["id"])["state"], "cancelled")
            jobs.close()

    def test_aggregation_weights_short_batch_and_exports_all_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            jobs = ScienceJobs(Path(tmp) / "science.sqlite3")
            job = jobs.prepare(25_000, 2026)
            with patch("science.count_hits", side_effect=[1000, 9000, 1000]):
                jobs.start(job["id"], True)
                jobs.worker.join(5)
            result = jobs.result(job["id"])
            self.assertEqual(result["state"], "completed")
            self.assertEqual(
                (result["hits"], result["processed_samples"]), (11000, 25000)
            )
            self.assertEqual(result["estimate"], 4 * 11000 / 25000)
            self.assertNotEqual(result["estimate"], (0.4 + 3.6 + 0.8) / 3)
            self.assertLess(result["ci95"][0], result["estimate"])
            self.assertGreater(result["ci95"][1], result["estimate"])
            rows = list(
                csv.DictReader(io.StringIO(jobs.export(job["id"], "csv")["content"]))
            )
            self.assertEqual(
                [int(row["samples"]) for row in rows], [10000, 10000, 5000]
            )
            self.assertEqual(
                json.loads(jobs.export(job["id"], "json")["content"])["hits"], 11000
            )
            with (
                patch("science.KERNEL", "future_v2"),
                patch("science.BATCH_SIZE", 5000),
            ):
                persisted = jobs.result(job["id"])
                self.assertEqual(
                    (
                        persisted["kernel"],
                        persisted["batch_size"],
                        persisted["total_batches"],
                    ),
                    ("monte_carlo_pi_v1", 10000, 3),
                )
                self.assertIn(
                    "monte_carlo_pi_v1", jobs.export(job["id"], "csv")["content"]
                )
            with self.assertRaises(ValueError):
                jobs.start(job["id"], True)
            jobs.close()

    def test_cancel_waits_for_current_batch_and_requires_partial_opt_in(self):
        entered, release = threading.Event(), threading.Event()
        with tempfile.TemporaryDirectory() as tmp:
            jobs = ScienceJobs(Path(tmp) / "science.sqlite3")
            job = jobs.prepare(30_000, 42)

            def kernel(*args):
                entered.set()
                release.wait(5)
                return 7000

            with patch("science.count_hits", side_effect=kernel):
                jobs.start(job["id"], True)
                self.assertTrue(entered.wait(5))
                self.assertEqual(jobs.stop(job["id"])["state"], "cancelling")
                release.set()
                jobs.worker.join(5)
            result = jobs.snapshot(job["id"])
            self.assertEqual(
                (result["state"], result["processed_samples"]),
                ("cancelled", BATCH_SIZE),
            )
            with self.assertRaisesRegex(ValueError, "partiel"):
                jobs.result(job["id"])
            self.assertEqual(jobs.result(job["id"], True)["state"], "cancelled")
            self.assertIn("cancelled", jobs.export(job["id"], "csv", True)["content"])
            jobs.close()

    def test_failures_deadline_and_restart_are_not_success_shaped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "science.sqlite3"
            jobs = ScienceJobs(path)
            job = jobs.prepare(1000, 0)
            with (
                patch("science.MAX_SECONDS", 0),
                self.assertLogs("science", level="ERROR"),
            ):
                jobs.start(job["id"], True)
                jobs.worker.join(5)
            self.assertEqual(jobs.snapshot(job["id"])["state"], "failed")
            with self.assertRaises(ValueError):
                jobs.result(job["id"])
            job = jobs.prepare(1000, 0)
            with (
                patch(
                    "threading.Thread.start", side_effect=RuntimeError("unavailable")
                ),
                self.assertRaises(RuntimeError),
            ):
                jobs.start(job["id"], True)
            self.assertEqual(jobs.snapshot(job["id"])["state"], "failed")
            job = jobs.prepare(1000, 0)
            with jobs.connect() as db:
                db.execute(
                    "UPDATE science_jobs SET state='running',batches=? WHERE id=?",
                    (
                        json.dumps([{"index": 0, "samples": 500, "hits": 392}]),
                        job["id"],
                    ),
                )
            restarted = ScienceJobs(path)
            result = restarted.snapshot(job["id"])
            self.assertEqual(
                (result["state"], result["processed_samples"]), ("interrupted", 500)
            )
            self.assertIn("reprise", result["error"])
            restarted.close()

    def test_sdk_api_authentication_consent_results_and_profile_isolation(self):
        with tempfile.TemporaryDirectory() as tmp, NotebookPortal(Path(tmp)) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def unauthenticated():
                connection = HTTPConnection("127.0.0.1", server.server_port)
                try:
                    connection.request(
                        "POST",
                        "/science/prepare",
                        json.dumps({"samples": 1000, "seed": 0}),
                    )
                    response = connection.getresponse()
                    response.read()
                    return response.status
                finally:
                    connection.close()

            try:
                self.assertEqual(unauthenticated(), 403)
                client = WCNClient(f"{server.origin}/#{server.key}")
                with self.assertRaises(WCNError):
                    client._post(
                        "/science/prepare",
                        {"samples": 1000, "seed": 0, "kernel": "arbitrary_python"},
                    )
                with self.assertRaises(WCNError):
                    client._post("/chat", {"messages": []})
                job = client.prepare(10_500, 42)
                with self.assertRaises(WCNError):
                    client.start(job["id"])
                client.start(job["id"], consent=True)
                progress = []
                status = client.wait(
                    job["id"],
                    on_progress=lambda row: progress.append(row["processed_samples"]),
                )
                result = client.result(job["id"])
                self.assertEqual(status["state"], "completed")
                self.assertEqual(progress[-1], 10500)
                self.assertEqual(
                    result["hits"], count_hits(42, 0, 10000) + count_hits(42, 1, 500)
                )
                self.assertIsNone(server.engine.process)
                self.assertIsNone(server.jobs.snapshot())
                with self.assertRaises(ValueError):
                    client.wait(job["id"], timeout=float("nan"))
                with self.assertRaises(WCNError):
                    WCNClient(f"{server.origin}/#{'0' * 64}")
                for url in [
                    "https://example.org/#" + "0" * 64,
                    "http://127.0.0.1:1234/#x",
                    "http://user:pass@127.0.0.1:1234/#" + "0" * 64,
                ]:
                    with self.assertRaises(ValueError):
                        WCNClient(url)
            finally:
                server.shutdown()
                thread.join(5)

    def test_profile_lock_prevents_two_agents_resetting_active_jobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with profile_lock(folder), self.assertRaises(OSError), profile_lock(folder):
                self.fail("Second agent unexpectedly acquired the same profile")
            with profile_lock(folder):
                pass

    def test_distributed_partition_is_exact_and_preserves_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote = SSHWorker.__new__(SSHWorker)

            def compute(seed, batches, timeout):
                return compute_chunk(
                    {"kernel": KERNEL, "seed": seed, "batches": batches}, root / "pi"
                )["batches"]

            with patch.object(remote, "compute", side_effect=compute) as call:
                jobs = ScienceJobs(root / "windows" / "science.sqlite3", remote)
                plan = jobs.prepare(125_500, 2026)
                jobs.start(plan["id"], True)
                jobs.worker.join(10)
                result = jobs.result(plan["id"])
            self.assertEqual(result["workers"], ["local", "raspberry"])
            self.assertEqual([b["index"] for b in result["batches"]], list(range(13)))
            self.assertEqual(result["batches"][-1]["samples"], 5500)
            self.assertEqual(result["processed_samples"], 125500)
            self.assertEqual(
                result["hits"],
                sum(
                    count_hits(2026, i, min(10000, 125500 - i * 10000))
                    for i in range(13)
                ),
            )
            self.assertEqual(
                {b["worker"] for b in result["batches"]}, {"local", "raspberry"}
            )
            self.assertEqual(call.call_count, 1)
            rows = list(
                csv.DictReader(io.StringIO(jobs.export(plan["id"], "csv")["content"]))
            )
            self.assertEqual(sum(int(row["samples"]) for row in rows), 125500)
            self.assertTrue(all(row["python"] and row["worker"] for row in rows))
            jobs.close()

    def test_distributed_cancel_finishes_only_inflight_chunk(self):
        entered, release = threading.Event(), threading.Event()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote = SSHWorker.__new__(SSHWorker)

            def compute(seed, batches, timeout):
                entered.set()
                if not release.wait(5):
                    raise TimeoutError("Test did not release remote chunk")
                return compute_chunk(
                    {"kernel": KERNEL, "seed": seed, "batches": batches}, root / "pi"
                )["batches"]

            jobs = ScienceJobs(root / "windows" / "science.sqlite3", remote)
            plan = jobs.prepare(1_000_000, 2026)
            with patch.object(remote, "compute", side_effect=compute) as call:
                jobs.start(plan["id"], True)
                try:
                    self.assertTrue(entered.wait(5))
                    jobs.stop(plan["id"])
                finally:
                    release.set()
                jobs.worker.join(10)
            result = jobs.result(plan["id"], True)
            self.assertEqual(result["state"], "cancelled")
            self.assertEqual(call.call_count, 1)
            self.assertLessEqual(result["processed_samples"], 100000)
            self.assertEqual(
                sum(b["worker"] == "raspberry" for b in result["batches"]), 5
            )
            jobs.close()

    def test_fixed_ssh_protocol_rejects_arbitrary_or_unbounded_work(self):
        valid = {
            "kernel": KERNEL,
            "seed": 2026,
            "batches": [{"index": 0, "samples": 1000}],
        }
        invalid = [
            {**valid, "kernel": "python"},
            {**valid, "code": "print(1)"},
            {**valid, "seed": True},
            {**valid, "batches": []},
            {**valid, "batches": valid["batches"] * 2},
            {**valid, "batches": [{"index": 1000, "samples": 1000}]},
            {**valid, "batches": [{"index": 0, "samples": 10001}]},
            {**valid, "batches": [{"index": False, "samples": 1000}]},
            {**valid, "batches": [{"index": 0, "samples": 1000, "path": "/tmp"}]},
        ]
        for payload in invalid:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                validate_chunk(payload)
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)
            with profile_lock(profile, "cpu.lock"), self.assertRaises(OSError):
                compute_chunk(valid, profile)

    def test_ssh_failures_and_invalid_results_are_explicit(self):
        remote = SSHWorker.__new__(SSHWorker)
        remote.command = ["ssh"]
        batches = [{"index": 1, "samples": 1000}]
        response = {
            "kernel": KERNEL,
            "batches": [
                {**batches[0], "hits": 785, "worker": "raspberry", "python": "3.12.16"}
            ],
        }
        cases = [
            subprocess.CompletedProcess([], 255, "", "connection refused"),
            subprocess.CompletedProcess([], 0, "not json", ""),
            subprocess.CompletedProcess(
                [], 0, json.dumps({**response, "batches": []}), ""
            ),
            subprocess.CompletedProcess(
                [],
                0,
                json.dumps(
                    {**response, "batches": [{**response["batches"][0], "hits": 1001}]}
                ),
                "",
            ),
            subprocess.CompletedProcess(
                [],
                0,
                json.dumps(
                    {**response, "batches": [{**response["batches"][0], "index": 2}]}
                ),
                "",
            ),
        ]
        for completed in cases:
            with (
                self.subTest(completed=completed),
                patch("science_ssh.subprocess.run", return_value=completed),
                self.assertRaises((ValueError, RuntimeError)),
            ):
                remote.compute(2026, batches, 1)
        with (
            patch(
                "science_ssh.subprocess.run",
                side_effect=subprocess.TimeoutExpired("ssh", 1),
            ),
            self.assertRaisesRegex(RuntimeError, "Délai"),
        ):
            remote.compute(2026, batches, 1)
        with tempfile.TemporaryDirectory() as tmp:
            jobs = ScienceJobs(Path(tmp) / "science.sqlite3", remote)
            plan = jobs.prepare(100000, 2026)
            with (
                patch.object(
                    remote, "compute", side_effect=RuntimeError("SSH indisponible")
                ),
                self.assertLogs("science", level="ERROR"),
            ):
                jobs.start(plan["id"], True)
                jobs.worker.join(5)
            status = jobs.snapshot(plan["id"])
            self.assertEqual(status["state"], "failed")
            self.assertIn("SSH indisponible", status["error"])
            self.assertLess(status["processed_samples"], 100000)
            jobs.close()

    def test_existing_history_migrates_without_changing_workers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "science.sqlite3"
            jobs = ScienceJobs(path)
            plan = jobs.prepare(1000, 0)
            jobs.stop(plan["id"])
            jobs.close()
            with jobs.connect() as db:
                db.execute("""CREATE TABLE old_history (
                    id TEXT PRIMARY KEY, state TEXT NOT NULL, seed INTEGER NOT NULL,
                    samples INTEGER NOT NULL, batches TEXT NOT NULL DEFAULT '[]',
                    elapsed REAL NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
                    python TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    kernel TEXT NOT NULL DEFAULT 'monte_carlo_pi_v1',
                    batch_size INTEGER NOT NULL DEFAULT 10000
                )""")
                db.execute("""INSERT INTO old_history SELECT
                    id,state,seed,samples,batches,elapsed,error,python,created,kernel,batch_size
                    FROM science_jobs""")
                db.execute("DROP TABLE science_jobs")
                db.execute("ALTER TABLE old_history RENAME TO science_jobs")
            migrated = ScienceJobs(path, SSHWorker.__new__(SSHWorker))
            self.assertEqual(migrated.snapshot(plan["id"])["workers"], ["local"])
            next_plan = migrated.prepare(1000, 0)
            migrated.remote_worker = None
            with self.assertRaisesRegex(ValueError, "Workers modifiés"):
                migrated.start(next_plan["id"], True)
            migrated.close()
