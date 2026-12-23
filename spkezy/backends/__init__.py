"""One warm recognizer, one session per recording."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from spkezy.backends import nemotron, parakeet, transcribe_cpp
from spkezy.dictation import DictationConfig


class Session(Protocol):
    def send(self, pcm: bytes) -> None: ...
    def finish(self) -> str: ...


class Backend(Protocol):
    @property
    def device(self) -> str: ...

    def session(self) -> AbstractContextManager[Session]: ...


def check_installation(config: DictationConfig) -> None:
    if config.model == "nemotron":
        nemotron.installation_paths()
    elif config.model in ("parakeet-ultra", "cohere-nano"):
        transcribe_cpp.model_path(config)


@contextmanager
def load_backend(config: DictationConfig, force_cpu: bool, log: Any) -> Iterator[Backend]:
    if config.model == "nemotron":
        with nemotron.serve(config.boost) as server:
            yield server
    elif config.model == "parakeet":
        model, device = parakeet.load_model(force_cpu, log)
        yield BatchBackend(lambda pcm: parakeet.transcribe(model, pcm), device)
    else:
        with transcribe_cpp.load(config) as transcribe:
            yield BatchBackend(transcribe)


@dataclass
class BatchBackend:
    transcribe: Callable[[bytes], str]
    device: str = "cpu"

    @contextmanager
    def session(self) -> Iterator[Session]:
        yield _BatchSession(self.transcribe)


class _BatchSession:
    def __init__(self, transcribe: Callable[[bytes], str]) -> None:
        self._transcribe = transcribe
        self._pcm = bytearray()

    def send(self, pcm: bytes) -> None:
        self._pcm.extend(pcm)

    def finish(self) -> str:
        return self._transcribe(bytes(self._pcm))
