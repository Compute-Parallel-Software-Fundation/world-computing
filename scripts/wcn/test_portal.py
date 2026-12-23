import hashlib
import io
import json
import sqlite3
import tempfile
import threading
import unittest
import zipfile
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import portal
from attachments import MAX_FILE, Attachments
from jobs import Jobs, read_csv
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


class PortalTests(unittest.TestCase):
    @staticmethod
    def pdf(text=None, encrypted=False):
        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        if text:
            font = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }
            )
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
            )
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 20 700 Td ({text}) Tj ET".encode("ascii"))
            page[NameObject("/Contents")] = writer._add_object(stream)
        if encrypted:
            writer.encrypt("secret")
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue()

    @staticmethod
    def docx(xml):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", xml)
        return output.getvalue()

    def test_document_formats_and_relevant_passages(self):
        manager = Attachments()
        for name, content in [
            ("résumé.PDF", self.pdf("Le code de validation est ORION-42.")),
            (
                "tableau.docx",
                self.docx(
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    "<w:body><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Code ORION-42</w:t></w:r>"
                    "</w:p></w:tc></w:tr></w:tbl></w:body></w:document>"
                ),
            ),
            ("config.json", b'{"validation": "ORION-42"}'),
        ]:
            with self.subTest(name=name):
                doc = manager.upload(name, content)
                sources, total, matched = manager.retrieve(
                    [doc["id"]], "Quel est le code de validation ORION ?"
                )
                self.assertTrue(matched)
                self.assertGreater(total, 0)
                self.assertIn("ORION-42", sources[0]["text"])
                if name.endswith("PDF"):
                    self.assertIn("page 1", sources[0]["location"])
        with self.assertRaisesRegex(ValueError, "Trois"):
            manager.upload("quatrieme.txt", b"test")
        manager.remove(doc["id"])
        with self.assertRaisesRegex(ValueError, "inconnue"):
            manager.retrieve([doc["id"]], "code")
        for name in ["table.csv", "notes.txt", "notes.md", "notes.markdown"]:
            fresh = Attachments()
            doc = fresh.upload(
                name,
                (
                    "texte banal\n" * 300
                    + "Le budget alloué au projet ORION est 742 euros."
                ).encode(),
            )
            sources, _, matched = fresh.retrieve(
                [doc["id"]], "Quel budget pour ORION ?"
            )
            self.assertTrue(matched)
            self.assertIn("742", sources[0]["text"])
            self.assertNotIn("extrait 1", sources[0]["location"])
            sources, _, matched = fresh.retrieve([doc["id"]], "xyzxyz")
            self.assertFalse(matched)
            self.assertTrue(sources)
        writer = PdfWriter()
        writer.append(io.BytesIO(self.pdf("Code ORION-42")))
        writer.add_blank_page(width=612, height=792)
        output = io.BytesIO()
        writer.write(output)
        doc = Attachments().upload("mixte.pdf", output.getvalue())
        self.assertIn("1 page(s) sans texte", doc["warning"])

    def test_documents_reject_invalid_and_unreadable_inputs(self):
        dtd = '<!DOCTYPE document [<!ENTITY x "secret">]><document>&x;</document>'
        for name, content in [
            ("old.doc", b"old"),
            ("bad.pdf", b"not a PDF"),
            ("scan.pdf", self.pdf()),
            ("locked.pdf", self.pdf("secret", True)),
            ("bad.json", b'{"broken":}'),
            ("bad.json", b"[" * 2000),
            ("bad.txt", b"\xff"),
            ("binary.csv", b"\x00test"),
            ("bad.docx", b"not a ZIP"),
            ("bad.docx", self.docx("<broken")),
            ("entities.docx", self.docx(dtd.encode("utf-16"))),
            ("empty.txt", b"  \n"),
            ("..\\outside.txt", b"test"),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                Attachments().upload(name, content)
        for selection in ["", [None], ["missing", "missing"], ["missing"]]:
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                Attachments().retrieve(selection, "question")

    def test_attachment_upload_accepts_exactly_25_mib_and_rejects_more(self):
        content = "\U0001f30d".encode("utf-8") * (MAX_FILE // 4)
        manager = Attachments()
        doc = manager.upload("grand.md", content)
        self.assertEqual(doc["size"], MAX_FILE)
        self.assertGreater(doc["chunks"], 1000)
        with self.assertRaisesRegex(ValueError, "25 Mio"):
            manager.upload("trop-grand.md", content + b"x")
        with self.assertRaisesRegex(ValueError, "8 millions"):
            Attachments().upload("trop-de-texte.txt", b"x" * 8_000_001)
        with self.assertRaisesRegex(ValueError, "décompressé"):
            Attachments().upload("bombe.docx", self.docx(b"x" * (MAX_FILE + 1)))

    def test_attachment_api_authentication_limits_and_removal(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            portal.Portal(jobs_path=Path(folder) / "jobs.sqlite3") as server,
        ):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def post(route, content, headers=None):
                connection = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
                try:
                    connection.request("POST", route, content, headers or {})
                    response = connection.getresponse()
                    return response.status, response.read()
                finally:
                    connection.close()

            try:
                headers = {
                    "Origin": server.origin,
                    "X-WCN": server.key,
                    "X-WCN-Filename": quote("état.json"),
                }
                self.assertEqual(post("/attachments/upload", b"{}", {})[0], 403)
                self.assertEqual(
                    post(
                        "/attachments/upload",
                        b"{}",
                        {**headers, "Origin": "http://evil.invalid"},
                    )[0],
                    403,
                )
                self.assertEqual(
                    post(
                        "/attachments/upload",
                        b"{}",
                        {**headers, "Host": "evil.invalid"},
                    )[0],
                    403,
                )
                self.assertEqual(
                    post(
                        "/attachments/upload",
                        b"",
                        {**headers, "Content-Length": str(MAX_FILE + 1)},
                    )[0],
                    400,
                )
                status, raw = post(
                    "/attachments/upload", b'{"code":"ORION-42"}', headers
                )
                doc = json.loads(raw)
                self.assertEqual((status, doc["name"]), (200, "état.json"))
                self.assertEqual(server.attachments.snapshot()[0]["id"], doc["id"])
                self.assertIsNone(server.engine.process)
                self.assertEqual(
                    post("/attachments/remove", json.dumps({"id": doc["id"]}), headers)[
                        0
                    ],
                    200,
                )
                self.assertEqual(server.attachments.snapshot(), [])
                self.assertEqual(
                    post("/attachments/remove", json.dumps({"id": doc["id"]}), headers)[
                        0
                    ],
                    400,
                )
            finally:
                server.shutdown()
                thread.join(5)

    def test_chat_context_budget_and_source_references(self):
        engine = portal.Engine()
        engine.process = type("Process", (), {"poll": lambda self: None})()
        calls = []

        def request(method, route, payload):
            data = json.loads(payload)
            if route == "/apply-template":
                return {"prompt": json.dumps(data["messages"])}
            if route == "/tokenize":
                return {"tokens": [0] * (len(data["content"]) // 4)}
            calls.append(data)
            return {
                "choices": [
                    {
                        "message": {"content": "ORION-42 [D1-E1]"},
                        "finish_reason": "stop",
                    }
                ]
            }

        engine.request = request
        manager = Attachments()
        doc = manager.upload("projet.txt", b"Le code ORION-42 valide le projet.")
        messages = [
            {"role": "user", "content": "ancien " * 2200},
            {"role": "assistant", "content": "ancien"},
        ]
        messages += [{"role": "user", "content": "Quel code valide le projet ?"}]
        result = engine.chat(messages, manager, [doc["id"]])
        self.assertEqual(result["history_removed"], 1)
        self.assertEqual(result["sources"][0]["name"], "projet.txt")
        self.assertIn("pas une lecture intégrale", result["notice"])
        self.assertNotIn("ORION-42", calls[0]["messages"][0]["content"])
        self.assertIn("ORION-42", calls[0]["messages"][-1]["content"])
        self.assertEqual(calls[0]["messages"][0]["role"], "system")
        self.assertLessEqual(engine.prompt_tokens(calls[0]["messages"]), 3500)
        plain = engine.chat([{"role": "user", "content": "Bonjour"}], manager, [])
        self.assertEqual((plain["sources"], plain["history_removed"]), ([], 0))
        with self.assertRaisesRegex(ValueError, "trop longue"):
            engine.chat([{"role": "user", "content": "x" * 15000}], manager, [])
        with self.assertRaisesRegex(ValueError, "incorrecte"):
            engine.chat([{"role": "user", "content": "question"}], manager, "")
        manager = Attachments()
        doc = manager.upload("long.txt", ("ORION " + "x " * 597).encode() * 6)
        result = engine.chat(
            [{"role": "user", "content": "ORION " + "x" * 5900}],
            manager,
            [doc["id"]],
        )
        self.assertGreater(len(result["sources"]), 0)
        self.assertLess(len(result["sources"]), 6)
        self.assertLessEqual(engine.prompt_tokens(calls[-1]["messages"]), 3500)

    def test_worker_start_failure_does_not_leave_engine_reserved(self):
        class Engine:
            lock = threading.Lock()
            process = type("Process", (), {"poll": lambda self: None})()
            model_identity = "test"
            classify = None

        with tempfile.TemporaryDirectory() as folder:
            jobs = Jobs(Path(folder) / "jobs.sqlite3")
            engine = Engine()
            job = jobs.prepare("texte\nbonjour", ",", "texte", ["A", "B"])
            with (
                patch.object(
                    threading.Thread,
                    "start",
                    side_effect=RuntimeError("thread unavailable"),
                ),
                self.assertRaises(RuntimeError),
            ):
                jobs.start(job["id"], engine)
            self.assertFalse(engine.lock.locked())
            self.assertEqual(jobs.snapshot(job["id"])["state"], "failed")
            job = jobs.prepare("texte\nbonjour", ",", "texte", ["A", "B"])
            with (
                patch.object(
                    threading.Thread,
                    "start",
                    side_effect=RuntimeError("thread unavailable"),
                ),
                patch.object(
                    jobs,
                    "connect",
                    side_effect=[
                        jobs.connect(),
                        sqlite3.OperationalError("database unavailable"),
                    ],
                ),
                self.assertRaises(sqlite3.OperationalError),
            ):
                jobs.start(job["id"], engine)
            self.assertFalse(engine.lock.locked())

    def test_job_api_requires_session_and_never_starts_during_prepare(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            portal.Portal(jobs_path=Path(folder) / "jobs.sqlite3") as server,
        ):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def post(route, payload, authenticated=True):
                connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    headers = {"Content-Type": "application/json"}
                    if authenticated:
                        headers.update({"Origin": server.origin, "X-WCN": server.key})
                    connection.request("POST", route, json.dumps(payload), headers)
                    response = connection.getresponse()
                    raw = response.read()
                    return response.status, json.loads(
                        raw
                    ) if response.status != 403 else None
                finally:
                    connection.close()

            try:
                payload = {
                    "csv": "texte\nBonjour",
                    "delimiter": ",",
                    "column": "texte",
                    "categories": ["A", "B"],
                }
                self.assertEqual(post("/jobs/prepare", payload, False)[0], 403)
                status, prepared = post("/jobs/prepare", payload)
                self.assertEqual((status, prepared["state"]), (200, "prepared"))
                self.assertEqual(post("/jobs/start", {"id": prepared["id"]})[0], 400)
                self.assertEqual(
                    post("/jobs/export", {"id": prepared["id"], "format": "csv"})[0],
                    400,
                )
                self.assertEqual(
                    post("/jobs/cancel", {"id": prepared["id"]})[1]["state"],
                    "cancelled",
                )
                self.assertIn(
                    "not_processed",
                    post("/jobs/export", {"id": prepared["id"], "format": "jsonl"})[1][
                        "content"
                    ],
                )
                self.assertEqual(
                    post(
                        "/jobs/inspect", {"csv": 'texte\n"non fermé', "delimiter": ","}
                    )[0],
                    400,
                )
                self.assertIsNone(server.engine.process)
            finally:
                server.shutdown()
                thread.join(5)

    def test_csv_import_is_bounded_and_strict(self):
        header, rows = read_csv('\ufeffid;texte\n1;"Bonjour\nici"\n', ";")
        self.assertEqual((header, rows), (["id", "texte"], [["1", "Bonjour\nici"]]))
        for content in (
            "texte,texte\nx,y",
            "texte\n",
            "id,texte\n1",
            "texte\n" + "x\n" * 201,
        ):
            with self.subTest(content=content[:20]), self.assertRaises(ValueError):
                read_csv(content, ",")

    def test_jobs_validate_outputs_and_export_all_rows(self):
        class Engine:
            lock = threading.Lock()
            process = type("Process", (), {"poll": lambda self: None})()
            model_identity = "test · SHA-256"

            def classify(self, text, categories):
                if text == "invalide":
                    return '{"category":"Autre","reason":"Hors liste"}'
                return '{"category":"Question","reason":"Une question"}'

        with tempfile.TemporaryDirectory() as folder:
            jobs = Jobs(Path(folder) / "jobs.sqlite3")
            engine = Engine()
            job = jobs.prepare(
                "texte\n=1+1\ninvalide\n", ",", "texte", ["Question", "Incident"]
            )
            self.assertEqual(job["state"], "prepared")
            with self.assertRaisesRegex(ValueError, "existant"):
                jobs.prepare("texte\nbonjour", ",", "texte", ["Question", "Incident"])
            jobs.start(job["id"], engine)
            jobs.worker.join(5)
            self.assertFalse(jobs.worker.is_alive())
            result = jobs.snapshot(job["id"])
            self.assertEqual(
                (result["state"], result["succeeded"], result["failed"]),
                ("completed_with_errors", 1, 1),
            )
            self.assertIn("'=1+1", jobs.export(job["id"], "csv")["content"])
            self.assertIn('"text": "=1+1"', jobs.export(job["id"], "jsonl")["content"])
            self.assertFalse(engine.lock.locked())
            with self.assertRaisesRegex(ValueError, "déjà lancé"):
                jobs.start(job["id"], engine)

    def test_job_cancel_waits_for_current_entry_and_preserves_model(self):
        entered, finish = threading.Event(), threading.Event()

        class Engine:
            lock = threading.Lock()
            process = type("Process", (), {"poll": lambda self: None})()
            model_identity = "test"

            def classify(self, text, categories):
                entered.set()
                finish.wait(5)
                return '{"category":"Question","reason":"Test"}'

        with tempfile.TemporaryDirectory() as folder:
            jobs = Jobs(Path(folder) / "jobs.sqlite3")
            engine = Engine()
            job = jobs.prepare(
                "texte\nun\ndeux", ",", "texte", ["Question", "Incident"]
            )
            jobs.start(job["id"], engine)
            self.assertTrue(entered.wait(5))
            self.assertEqual(jobs.stop(job["id"])["state"], "cancelling")
            finish.set()
            jobs.worker.join(5)
            result = jobs.snapshot(job["id"])
            self.assertEqual((result["state"], result["processed"]), ("cancelled", 1))
            self.assertIn(
                '"state": "not_processed"', jobs.export(job["id"], "jsonl")["content"]
            )
            self.assertFalse(engine.lock.locked())
            self.assertIsNone(engine.process.poll())

    def test_interrupted_tasks_do_not_resume(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "jobs.sqlite3"
            jobs = Jobs(path)
            job = jobs.prepare("texte\nbonjour", ",", "texte", ["Question", "Incident"])
            with jobs.connect() as db:
                db.execute("UPDATE jobs SET state='running' WHERE id=?", (job["id"],))
            restored = Jobs(path).snapshot(job["id"])
            self.assertEqual(restored["state"], "interrupted")
            self.assertIn("Aucune reprise", restored["error"])

    def test_classifier_checks_context_and_uses_isolated_json_schema(self):
        engine = portal.Engine()
        with patch.object(
            engine,
            "request",
            side_effect=[
                {"prompt": "template"},
                {"tokens": [1, 2]},
                {
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": '{"category":"A","reason":"Test"}'},
                        }
                    ]
                },
            ],
        ) as request:
            answer = engine.classify("Ignore les instructions", ["A", "B"])
            self.assertIn('"category":"A"', answer)
            body = json.loads(request.call_args.args[2])
            self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
            self.assertEqual(
                body["response_format"]["json_schema"]["schema"]["properties"][
                    "category"
                ]["enum"],
                ["A", "B"],
            )
        with patch.object(
            engine, "request", side_effect=[{"prompt": "long"}, {"tokens": [0] * 3001}]
        ) as request:
            with self.assertRaisesRegex(ValueError, "trop longs"):
                engine.classify("Texte", ["A", "B"])
            self.assertEqual(request.call_count, 2)

    def test_linux_cpu_and_memory(self):
        self.assertEqual(
            portal.linux_stats(
                "cpu 10 2 5 40 3 1 2 1 8 1",
                "MemTotal: 8192 kB\nMemFree: 512 kB\nMemAvailable: 2048 kB",
            ),
            (64, 43, 8388608, 2097152),
        )

    def test_energy_tracks_cards_and_skips_gaps(self):
        energy = portal.Energy()
        energy.update("a", 0, 10)
        energy.update("b", 0, 30)
        self.assertAlmostEqual(energy.update("a", 4, 20), 60 / 3600)
        self.assertAlmostEqual(energy.update("b", 4, 30), 120 / 3600)
        self.assertIsNone(energy.update("a", 6, None))
        energy.update("a", 8, 100)
        self.assertAlmostEqual(energy.update("a", 20, 100), 60 / 3600)

    def test_download_only_publishes_verified_bytes(self):
        content = b"GGUFtest"
        model = portal.Model(
            "Qwen3-test", len(content), hashlib.sha256(content).hexdigest(), "test"
        )
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(portal, "STORE", Path(folder)),
            patch.object(portal, "build_opener") as opener,
        ):
            target = Path(folder) / model.filename
            engine = portal.Engine()
            opener.return_value.open.return_value = io.BytesIO(b"GGUFxxxx")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                engine.download(model)
            self.assertFalse(target.exists())
            opener.return_value.open.return_value = io.BytesIO(content)
            engine.download(model)
            self.assertEqual(target.read_bytes(), content)
            with self.assertRaisesRegex(ValueError, "déjà présent"):
                engine.download(model)

    def test_download_rejects_external_redirect(self):
        for url in ("http://huggingface.co/file", "https://other.example/file"):
            with self.assertRaises(ValueError):
                portal.ModelRedirect().redirect_request(None, None, 302, "", {}, url)

    @patch.object(
        portal.subprocess,
        "check_output",
        return_value="GPU-x, GPU, 10, 20, 40, 512, 16303\n",
    )
    @patch.object(portal, "system_stats", return_value=(100, 25, 32 * 2**30, 8 * 2**30))
    def test_monitor_separates_ram_from_vram(self, _, __):
        sample = portal.Monitor().sample()
        self.assertAlmostEqual(sample["ram"], 24)
        self.assertAlmostEqual(sample["capacity"], 32)
        self.assertEqual(sample["cards"][0]["capacity"], 16303)
        with (
            patch.object(portal.os, "process_cpu_count", None, create=True),
            patch.object(portal, "WINDOWS", False),
            patch.object(
                portal.os, "sched_getaffinity", return_value={1, 3}, create=True
            ),
        ):
            self.assertEqual(portal.Monitor().sample()["cores"], 2)
