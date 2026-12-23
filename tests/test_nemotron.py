import json
import socket
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from spkezy import nemotron
from websockets.sync.connection import Connection

pytestmark = pytest.mark.unit


def test_backend_defaults_to_parakeet_and_vocabulary_is_optional() -> None:
    assert nemotron.load_dictation_config({}) is None
    assert nemotron.load_dictation_config(
        {"dictation": {"backend": "nemotron"}}
    ) == nemotron.Vocabulary({}, {})


def test_german_alias_matches_sharp_s_and_double_s() -> None:
    vocab = nemotron.load_dictation_config(
        {"dictation": {"backend": "nemotron", "replacements": {"Straße": "road"}}}
    )
    assert vocab is not None
    assert vocab.correct("Straße STRASSE Straßen") == "road road Straßen"


def test_weighted_terms_override_plain_phrases_and_replacements_match_whole_words() -> None:
    vocab = nemotron.load_dictation_config(
        {
            "dictation": {
                "backend": "nemotron",
                "phrases": ["NixOS", "Rematiq"],
                "boost": {"Rematiq": 2.5, "spkezy": 2},
                "replacements": {"ramatic": "Rematiq", "rematic": "Rematiq", "a.b": "ramatic"},
            }
        }
    )
    assert vocab is not None
    assert vocab.boost == {"NixOS": 1, "Rematiq": 2.5, "spkezy": 2}
    assert (
        vocab.correct("Ramatic, REMATIC! dramatic a.b axb")
        == "Rematiq, Rematiq! dramatic ramatic axb"
    )


@pytest.mark.parametrize("weight", [0, -1, 5.1, True, "2", float("nan")])
def test_invalid_boost_is_rejected(weight: object) -> None:
    with pytest.raises(ValueError, match="boost"):
        nemotron.load_dictation_config(
            {"dictation": {"backend": "nemotron", "boost": {"a": weight}}}
        )


@pytest.mark.parametrize("aliases", [[], {"": "x"}, {"a": 2}, {"a": ""}])
def test_invalid_aliases_are_rejected(aliases: object) -> None:
    with pytest.raises(ValueError, match="replacements"):
        nemotron.load_dictation_config(
            {"dictation": {"backend": "nemotron", "replacements": aliases}}
        )


@pytest.mark.parametrize("phrases", ["word", [3], [" "]])
def test_invalid_vocabulary_is_rejected(phrases: object) -> None:
    with pytest.raises(ValueError, match="phrases"):
        nemotron.load_dictation_config({"dictation": {"backend": "nemotron", "phrases": phrases}})


def test_missing_model_fails_before_starting_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(nemotron, "get_data_dir", lambda: tmp_path)
    with pytest.raises(FileNotFoundError, match="Nemotron"), nemotron.serve({}):
        pytest.fail("server started without a model")


def test_stalled_reader_cannot_block_writes_indefinitely(monkeypatch: pytest.MonkeyPatch) -> None:
    ws = MagicMock(spec=Connection)
    ws.recv.side_effect = ['{"type":"session.created"}', '{"type":"session.updated"}']
    connect = MagicMock()
    connect.return_value.__enter__.return_value = ws
    monkeypatch.setattr(nemotron, "connect", connect)
    child = MagicMock()
    child.poll.return_value = None
    sender, receiver = socket.socketpair()
    with sender, receiver:
        ws.socket = sender
        with nemotron.Nemotron(child, 1234, "key", {}).stream() as stream:
            assert any(sender.getsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, 16))
            sender.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
            sender.setblocking(False)
            with pytest.raises(BlockingIOError):
                sender.sendall(bytes(1024 * 1024))
            sender.setblocking(True)
            ws.send.side_effect = sender.sendall
            with pytest.raises(BlockingIOError):
                stream.send(b"pcm")


def test_stream_configures_vocabulary_and_cancels_without_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = MagicMock(spec=Connection)
    ws.recv.side_effect = ['{"type":"session.created"}', '{"type":"session.updated"}']
    ws.socket = MagicMock()
    connect = MagicMock()
    connect.return_value.__enter__.return_value = ws
    monkeypatch.setattr(nemotron, "connect", connect)
    child = MagicMock()
    child.poll.return_value = None
    with nemotron.Nemotron(child, 1234, "key", {"Hormus": 1, "Rematiq": 2.5}).stream():
        pass
    ws.send.assert_called_once()
    session = json.loads(ws.send.call_args.args[0])["session"]
    assert session["speech_contexts"] == [
        {"boost": 1, "phrases": ["Hormus"]},
        {"boost": 2.5, "phrases": ["Rematiq"]},
    ]
    assert session["language"] == "auto"
    connect.return_value.__exit__.assert_called_once()


def test_stream_joins_finals_before_and_after_stop_and_ignores_partials() -> None:
    ws = MagicMock(spec=Connection)
    ws.recv.side_effect = [
        '{"type":"conversation.item.input_audio_transcription.delta","delta":"draft"}',
        '{"type":"conversation.item.input_audio_transcription.completed","transcript":"Hello"}',
        TimeoutError(),
        '{"type":"conversation.item.input_audio_transcription.completed","transcript":" world."}',
        '{"type":"input_audio_buffer.committed"}',
    ]
    stream = nemotron.Dictation(ws)
    stream.send(b"pcm")
    ws.send.assert_called_once_with(b"pcm")
    assert stream.finish() == "Hello world."
    assert json.loads(ws.send.call_args.args[0])["type"] == "input_audio_buffer.commit"


@pytest.mark.parametrize("error", [TimeoutError(), ConnectionError(), '{"type":"error"}'])
def test_incomplete_stream_never_returns_partial_text(error: Exception | str) -> None:
    ws = MagicMock(spec=Connection)
    ws.recv.side_effect = [
        '{"type":"conversation.item.input_audio_transcription.completed","transcript":"partial"}',
        error,
    ]
    with pytest.raises((TimeoutError, ConnectionError, RuntimeError)):
        nemotron.Dictation(ws).finish()
