"""Révisions GGUF prises en charge par le client Windows."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    name: str
    size: int
    digest: str
    revision: str | None = None

    @property
    def filename(self) -> str:
        return self.name + ".gguf"

    @property
    def url(self) -> str:
        if not self.revision:
            raise ValueError("Référence locale uniquement")
        repo = self.name.rsplit("-", 1)[0]
        return f"https://huggingface.co/Qwen/{repo}-GGUF/resolve/{self.revision}/{self.filename}"


MODELS = (
    Model(
        "Qwen3-4B-Q4_K_M",
        2497280256,
        "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
        "bc640142c66e1fdd12af0bd68f40445458f3869b",
    ),
    Model(
        "Qwen3-14B-Q4_K_M",
        9001752960,
        "500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0",
        "530227a7d994db8eca5ab5ced2fb692b614357fd",
    ),
    Model(
        "Qwen3-14B-Q5_K_M",
        10514570624,
        "305309039ea44df963c01f66d65e949f8eebca238554916df437f02295a3a413",
    ),
)


def identify(filename: str, digest: str) -> Model | None:
    for model in MODELS:
        if filename.casefold() == model.filename.casefold() and digest != model.digest:
            raise ValueError(f"Empreinte incorrecte pour {model.name}")
    return next((model for model in MODELS if model.digest == digest), None)
