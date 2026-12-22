import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import portal


class PortalTests(unittest.TestCase):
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
