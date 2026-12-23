import sys
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
from spkezy.backends import load_backend, transcribe_cpp
from spkezy.dictation import DictationConfig

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("name", "style", "options"),
    [
        ("parakeet-ultra", "clean", {"vocabulary": ["PipeWire"]}),
        ("cohere-nano", "clean", {"transcript_style": "clean"}),
        ("cohere-nano", "verbatim", {"transcript_style": "verbatim"}),
    ],
)
def test_native_backend_converts_pcm_and_passes_only_supported_options(
    name: str,
    style: str,
    options: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transcribe_cpp, "get_data_dir", lambda: tmp_path)
    weights = tmp_path / "models" / f"{name}.gguf"
    weights.parent.mkdir()
    weights.touch()
    native = MagicMock()
    monkeypatch.setitem(sys.modules, "transcribe_cpp", native)
    model = native.Model.return_value.__enter__.return_value
    session = model.session.return_value.__enter__.return_value
    session.run.return_value.text = "result"
    config = DictationConfig(model=name, style=style, vocabulary=["PipeWire"])
    with load_backend(config, False, MagicMock()) as backend:
        with backend.session() as turn:
            turn.send(b"\x00\x80\x00\x00")
            turn.send(b"\x00\x40")
            assert turn.finish() == "result"
        native.Model.assert_called_once_with(weights, backend="cpu")
        samples = session.run.call_args.args[0]
        assert samples.dtype == np.float32
        assert samples.tolist() == [-1, 0, 0.5]
        assert session.run.call_args.kwargs == {"timestamps": "none", **options}
    model.session.return_value.__exit__.assert_called_once()
    native.Model.return_value.__exit__.assert_called_once()


def test_missing_native_weights_fail_before_loading_runtime(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(transcribe_cpp, "get_data_dir", lambda: tmp_path)
    monkeypatch.setitem(sys.modules, "transcribe_cpp", None)
    with (
        pytest.raises(FileNotFoundError, match="cohere-nano.gguf"),
        load_backend(DictationConfig(model="cohere-nano"), False, MagicMock()),
    ):
        pytest.fail("Expected missing model error")
