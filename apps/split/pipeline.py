"""SmolLM2-135M : deux partitions, caches locaux et un flux mTLS borné."""

import argparse
import hashlib
import shutil
import socket
import ssl
import struct
import sys
import time
from pathlib import Path

import torch
from safetensors.torch import load_file, save_file
from tokenizers import Tokenizer
from transformers import LlamaConfig, LlamaForCausalLM, LlamaModel

sys.path.append(str(Path(__file__).resolve().parents[1] / "api"))
from private_tls import check_address, server_credentials

FILES = {
    "back.safetensors": "425e34a8d3950c83a08f737aa1da47bd33373217687eeb100544e3cd70dadc7c",
    "front.safetensors": "9a92a3efb1e7113a1aaf0251e815c57c8d47089335948a7345b5955140b28434",
    "config.json": "1d556eab73b69c7f11f64c557a2f9c6f440bd4c6b89bb2584a6b498c92603843",
    "tokenizer.json": "9ca9acddb6525a194ec8ac7a87f24fbba7232a9a15ffa1af0c1224fcd888e47c",
    "model.safetensors": "80521b40281d6ce74e35c9282c22539e75aa0ac8578892b2a59955ef78d55da1",
}
PORT = 9445
WIDTH = 576
LIMIT = 128
STEPS = 32
HELLO = b"OCN-SMOL-15/30-kv-v2\n"


def verified(folder: Path, name: str) -> Path:
    path = folder / name
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != FILES[name]:
            raise ValueError(f"Empreinte incorrecte : {path}")
    return path


def split(source: Path, output: Path) -> None:
    weights = load_file(verified(source, "model.safetensors"))
    front, back = {}, {}
    for key, value in weights.items():
        name = key.removeprefix("model.")
        if name.startswith("layers."):
            _, index, part = name.split(".", 2)
            if int(index) >= 15:
                back[f"layers.{int(index) - 15}.{part}"] = value
                continue
        (back if name == "norm.weight" else front)[name] = value
    output.mkdir(parents=True, exist_ok=False)
    for name, tensors in (("front", front), ("back", back)):
        target = output / name
        target.mkdir()
        shutil.copyfile(verified(source, "config.json"), target / "config.json")
        save_file(tensors, target / f"{name}.safetensors")
    shutil.copyfile(
        verified(source, "tokenizer.json"), output / "front" / "tokenizer.json"
    )


def model(folder: Path, side: str) -> LlamaModel:
    config = LlamaConfig.from_json_file(str(verified(folder, "config.json")))
    config.num_hidden_layers = 15
    config.use_cache = False
    config._attn_implementation = "eager"
    if side == "back":
        config.vocab_size = 1
    module = LlamaModel(config)
    if side == "front":
        module.norm = torch.nn.Identity()
    else:
        module.embed_tokens = torch.nn.Identity()
    module.load_state_dict(
        load_file(verified(folder, f"{side}.safetensors")), strict=True
    )
    return module.eval()


def receive(conn: ssl.SSLSocket, count: int) -> bytes:
    data = bytearray()
    while len(data) < count:
        block = conn.recv(count - len(data))
        if not block:
            raise ConnectionError("Segment distant déconnecté")
        data.extend(block)
    return bytes(data)


def tensor(conn: ssl.SSLSocket, length: int) -> torch.Tensor:
    values = torch.frombuffer(
        bytearray(receive(conn, length * WIDTH * 4)), dtype=torch.float32
    )
    if not torch.isfinite(values).all():
        raise ValueError("Activation non finie")
    return values.view(1, length, WIDTH)


def worker(folder: Path, certs: Path, host: str, device: str = "cpu") -> None:
    module = model(folder, "back").to(device)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    ctx.load_verify_locations(cafile=str(certs / "server.crt"))
    ctx.load_cert_chain(certs / "agent.crt", certs / "agent.key")
    with (
        socket.create_connection((host, PORT), timeout=30) as raw,
        ctx.wrap_socket(raw, server_hostname=host) as conn,
    ):
        conn.sendall(HELLO)
        cache = None
        positions = 0
        for step in range(STEPS + 1):
            length = struct.unpack("!H", receive(conn, 2))[0]
            if length == 0:
                return
            positions += length
            if positions > LIMIT or step == STEPS or (step and length != 1):
                raise ValueError("Limite de génération dépassée")
            inputs = tensor(conn, length)
            started = time.perf_counter_ns()
            output = module(
                inputs_embeds=inputs.to(device), use_cache=True, past_key_values=cache
            )
            cache = output.past_key_values
            hidden = (
                output.last_hidden_state[0, -1].cpu().contiguous().numpy().tobytes()
            )
            conn.sendall(struct.pack("!Q", time.perf_counter_ns() - started) + hidden)


def coordinator(
    folder: Path,
    certs: Path,
    host: str,
    alias: str,
    prompt: str,
    steps: int,
    device: str = "cpu",
) -> list[int]:
    module = model(folder, "front").to(device)
    tokenizer = Tokenizer.from_file(str(verified(folder, "tokenizer.json")))
    tokens = tokenizer.encode(prompt).ids
    if not 1 <= steps <= STEPS or not tokens or len(tokens) + steps > LIMIT:
        raise ValueError("Question vide ou contexte de 128 jetons dépassé")
    result = []
    ctx, approved = server_credentials(certs, [alias])
    with socket.create_server((host, PORT), backlog=1) as listener:
        listener.settimeout(120)
        print("Prêt pour le second segment", flush=True)
        raw, _ = listener.accept()
        with raw:
            raw.settimeout(30)
            with ctx.wrap_socket(raw, server_side=True) as conn:
                if (
                    conn.getpeercert(binary_form=True) not in approved
                    or receive(conn, len(HELLO)) != HELLO
                ):
                    raise ValueError("Segment non approuvé")
                cache = None
                exchanges = remote = transferred = 0
                started = time.perf_counter_ns()
                for step in range(steps):
                    current = tokens if step == 0 else tokens[-1:]
                    output = module(
                        input_ids=torch.tensor([current], device=device),
                        use_cache=True,
                        past_key_values=cache,
                    )
                    cache = output.past_key_values
                    payload = (
                        output.last_hidden_state.cpu().contiguous().numpy().tobytes()
                    )
                    transferred += len(payload) + WIDTH * 4
                    before = time.perf_counter_ns()
                    conn.sendall(struct.pack("!H", len(current)) + payload)
                    remote += struct.unpack("!Q", receive(conn, 8))[0]
                    returned = tensor(conn, 1)
                    exchanges += time.perf_counter_ns() - before
                    logits = torch.nn.functional.linear(
                        returned.to(device), module.embed_tokens.weight
                    )
                    token = int(logits.argmax())
                    if token == 0:
                        break
                    tokens.append(token)
                    result.append(token)
                conn.sendall(b"\x00\x00")
                elapsed = (time.perf_counter_ns() - started) / 1e9
                print(
                    f"{conn.version()} · {len(result)} jetons · {elapsed:.3f} s · {len(result) / elapsed:.2f} jetons/s · {transferred} octets de tenseurs"
                )
                print(
                    f"Allers-retours cumulés : {exchanges / 1e6:.2f} ms · calcul B déclaré : {remote / 1e6:.2f} ms"
                )
    print(tokenizer.decode(result))
    return result


@torch.inference_mode()
def verify(source: Path, output: Path) -> None:
    reference = LlamaForCausalLM.from_pretrained(
        source,
        local_files_only=True,
        use_safetensors=True,
        attn_implementation="eager",
        dtype=torch.float32,
    ).eval()
    front = model(output / "front", "front")
    back = model(output / "back", "back")
    ids = torch.tensor([[1, 42, 314, 159]])
    hidden = back(
        inputs_embeds=front(input_ids=ids).last_hidden_state
    ).last_hidden_state
    logits = torch.nn.functional.linear(hidden, front.embed_tokens.weight)
    torch.testing.assert_close(
        logits, reference(ids, use_cache=False).logits, rtol=1e-5, atol=1e-5
    )
    print("Logits des deux segments conformes au modèle complet")


@torch.inference_mode()
def main() -> None:
    torch.set_num_threads(min(4, torch.get_num_threads()))
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("source", type=Path)
    prepare.add_argument("output", type=Path)
    for name in ("coordinate", "join"):
        command = commands.add_parser(name)
        command.add_argument("folder", type=Path)
        command.add_argument("certs", type=Path)
        command.add_argument("host")
        command.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
        if name == "coordinate":
            command.add_argument("alias")
            command.add_argument(
                "--tokens", type=int, choices=range(1, STEPS + 1), default=12
            )
    args = parser.parse_args()
    if args.command == "prepare":
        split(args.source, args.output)
        verify(args.source, args.output)
        return
    check_address(args.host)
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("CUDA indisponible dans cet environnement PyTorch")
    if args.command == "join":
        worker(args.folder, args.certs, args.host, args.device)
    else:
        prompt = input("Texte non sensible à compléter sur les deux PC approuvés : ")
        coordinator(
            args.folder,
            args.certs,
            args.host,
            args.alias,
            prompt,
            args.tokens,
            args.device,
        )


if __name__ == "__main__":
    main()
