import json
import socket
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from spkezy.backends import nemotron
from websockets.sync.connection import Connection

pytestmark = pytest.mark.unit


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
        with nemotron.Nemotron(child, 1234, "key", {}).session() as stream:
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
    with nemotron.Nemotron(child, 1234, "key", {"Hormus": 1, "Rematiq": 2.5}).session():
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
