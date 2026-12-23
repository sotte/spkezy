"""Local GGUF inference for Parakeet Ultra and Cohere Nano."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from spkezy.dictation import DictationConfig
from spkezy.runtime import get_data_dir


def model_path(config: DictationConfig) -> Path:
    path = get_data_dir() / "models" / f"{config.model}.gguf"
    if not path.is_file():
        raise FileNotFoundError(f"Missing {path}. Install the Q8 weights (see README.md).")
    return path


@contextmanager
def load(config: DictationConfig) -> Iterator[Callable[[bytes], str]]:
    path = model_path(config)
    import numpy as np
    import transcribe_cpp as tc

    with tc.Model(path, backend="cpu") as model, model.session(n_threads=6) as session:

        def transcribe(pcm: bytes) -> str:
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
            if config.model == "parakeet-ultra":
                return session.run(samples, timestamps="none", vocabulary=config.vocabulary).text
            style = "clean" if config.style == "clean" else "verbatim"
            return session.run(samples, timestamps="none", transcript_style=style).text

        yield transcribe
