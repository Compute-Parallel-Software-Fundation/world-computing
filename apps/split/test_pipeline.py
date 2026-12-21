"""Tests du protocole sans poids ; exécuter avec le Python de apps/split."""

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import torch
from pipeline import HELLO, WIDTH, coordinator, receive, worker


class PipelineTest(unittest.TestCase):
    def test_disconnect(self) -> None:
        conn = MagicMock()
        conn.recv.side_effect = [b"a", b""]
        with self.assertRaises(ConnectionError):
            receive(conn, 2)

    def test_only_one_position_after_first_frame(self) -> None:
        with (
            patch("pipeline.model") as model,
            patch("pipeline.ssl.SSLContext") as context,
            patch("pipeline.socket.create_connection"),
        ):
            conn = context.return_value.wrap_socket.return_value.__enter__.return_value
            conn.recv.side_effect = [b"\x00\x02", bytes(2 * WIDTH * 4), b"\x00\x02"]
            module = model.return_value.to.return_value
            module.return_value.last_hidden_state = torch.zeros(1, 2, WIDTH)
            with self.assertRaises(ValueError):
                worker(Path(), Path(), "127.0.0.1")
            module.assert_called_once()

    def test_cached_generation(self) -> None:
        with (
            patch("pipeline.model") as model,
            patch("pipeline.verified"),
            patch("pipeline.Tokenizer") as tokenizer,
            patch("pipeline.server_credentials") as credentials,
            patch("pipeline.socket.create_server") as server,
        ):
            context = MagicMock()
            credentials.return_value = context, {b"cert": "beta"}
            server.return_value.__enter__.return_value.accept.return_value = (
                MagicMock(),
                None,
            )
            conn = context.wrap_socket.return_value.__enter__.return_value
            conn.getpeercert.return_value = b"cert"
            conn.recv.side_effect = [HELLO] + [
                bytes(8),
                torch.ones(WIDTH).numpy().tobytes(),
            ] * 3
            tokenizer.from_file.return_value.encode.return_value.ids = [1, 2, 3, 4]
            tokenizer.from_file.return_value.decode.return_value = "ok"
            module = model.return_value.to.return_value
            module.embed_tokens.weight = torch.stack(
                [torch.zeros(WIDTH), torch.ones(WIDTH)]
            )

            def forward(input_ids, **kwargs):
                return MagicMock(
                    last_hidden_state=torch.zeros(1, input_ids.shape[1], WIDTH),
                    past_key_values="cache",
                )

            module.side_effect = forward
            self.assertEqual(
                coordinator(Path(), Path(), "127.0.0.1", "beta", "test", 3), [1, 1, 1]
            )
            self.assertEqual(
                [len(call.args[0]) for call in conn.sendall.call_args_list],
                [2 + 4 * WIDTH * 4, 2 + WIDTH * 4, 2 + WIDTH * 4, 2],
            )
            self.assertEqual(module.call_args.kwargs["past_key_values"], "cache")
