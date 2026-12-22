import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import wcn


class ClientTest(unittest.TestCase):
    def test_reference_counts(self):
        self.assertEqual(
            [wcn.count_primes(i) for i in range(4)], [22044, 19494, 18700, 18260]
        )

    @patch("wcn.rpc")
    def test_one_lease(self, rpc):
        lease = "11111111-1111-4111-8111-111111111111"
        rpc.side_effect = ["1:" + lease, "verified"]
        wcn.one_batch("token")
        self.assertEqual(
            rpc.call_args_list,
            [
                call("cpu_job", "token", action="consent_one"),
                call("cpu_job", "token", action="submit", lease=lease, answer=19494),
            ],
        )

    @patch("wcn.rpc")
    def test_refused_or_invalid_batch(self, rpc):
        for reply in ("denied", "4:11111111-1111-4111-8111-111111111111"):
            rpc.reset_mock()
            rpc.return_value = reply
            with self.assertRaises(RuntimeError):
                wcn.one_batch("token")
            rpc.assert_called_once()

    @patch("wcn.os.sched_getaffinity", return_value={0, 1}, create=True)
    @patch("wcn.os.sysconf", return_value=65536, create=True)
    @patch("wcn.getpass.getpass", return_value="a" * 64)
    @patch("builtins.input", side_effect=["non", "oui", "oui"])
    @patch("wcn.rpc", side_effect=[False, True])
    def test_pairing_requires_consent_and_acceptance(self, rpc, *_):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "device"
            wcn.share(path)
            rpc.assert_not_called()
            with self.assertRaises(RuntimeError):
                wcn.share(path)
            self.assertFalse(path.exists())
            with (
                patch("wcn.time.sleep", side_effect=KeyboardInterrupt),
                self.assertRaises(KeyboardInterrupt),
            ):
                wcn.share(path)
            self.assertEqual(path.read_text(), rpc.call_args.kwargs["replacement"])
            self.assertNotEqual(path.read_text(), "a" * 64)
