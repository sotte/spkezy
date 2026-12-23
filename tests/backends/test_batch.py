import wave
from pathlib import Path
from unittest.mock import Mock

import pytest
from spkezy.backends import BatchBackend, parakeet

pytestmark = pytest.mark.unit


def test_cancelled_turn_does_not_transcribe_or_leak_into_next_turn() -> None:
    transcribe = Mock(return_value="final")
    backend = BatchBackend(transcribe)
    with backend.session() as cancelled:
        cancelled.send(b"discard")
    with backend.session() as session:
        session.send(b"one")
        session.send(b"two")
        transcribe.assert_not_called()
        assert session.finish() == "final"
    transcribe.assert_called_once_with(b"onetwo")


def test_parakeet_removes_temporary_wav_even_if_decoding_fails() -> None:
    def fail_after_reading_wav(paths: list[str], verbose: bool) -> None:
        with wave.open(paths[0]) as wav:
            assert wav.getframerate() == 16000
            assert wav.readframes(1) == b"ab"
        raise ValueError("decode failed")

    model = Mock()
    model.transcribe.side_effect = fail_after_reading_wav
    with pytest.raises(ValueError, match="decode failed"):
        parakeet.transcribe(model, b"ab")
    assert not Path(model.transcribe.call_args.args[0][0]).exists()
