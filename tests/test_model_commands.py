import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

import pytest
from spkezy import __main__ as client
from spkezy.dictation import DictationConfig
from spkezy.io import DaemonState, StateManager, UnixSocketServer

pytestmark = pytest.mark.unit


def test_list_models_offline(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["spkezy", "model", "list"])
    monkeypatch.setattr(client, "send_command", Mock(side_effect=AssertionError))
    client.main()
    assert capsys.readouterr().out.splitlines() == [
        "parakeet",
        "nemotron",
        "parakeet-ultra",
        "cohere-nano (clean, verbatim)",
    ]


@pytest.mark.parametrize(
    "command", ["model use other", "model use cohere-nano raw", "model use nemotron clean"]
)
def test_invalid_switch_rejected_without_waking_daemon(command: str, tmp_path: Path) -> None:
    manager = StateManager()
    server = UnixSocketServer(tmp_path / "sock", manager, Mock())
    assert server._dispatch_command(command)["status"] == "error"
    assert manager.pending is None
    assert server._dispatch_command("model current")["model"] == "parakeet"


def test_recording_reserves_idle_until_turn_is_complete(tmp_path: Path) -> None:
    manager = StateManager()
    server = UnixSocketServer(tmp_path / "sock", manager, Mock())
    assert server._dispatch_command("start")["status"] == "ok"
    assert manager.state == DaemonState.RECORDING
    assert manager.switch("nemotron")["status"] == "error"
    assert server._dispatch_command("stop")["status"] == "ok"
    assert manager.state == DaemonState.TRANSCRIBING
    assert manager.switch("nemotron")["status"] == "error"
    assert manager.wait_for_action()
    assert manager.wait_for_stop(0)


def test_shutdown_releases_waiting_switch_client() -> None:
    manager = StateManager()
    with ThreadPoolExecutor() as pool:
        future = pool.submit(manager.switch, "nemotron")
        try:
            assert pool.submit(manager.wait_for_action).result(timeout=3)
        finally:
            manager.request_shutdown()
        assert future.result(timeout=3)["status"] == "error"


def test_client_waits_for_model_switch_and_reports_style(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    manager = StateManager(DictationConfig(model="cohere-nano"))
    server = UnixSocketServer(tmp_path / "sock", manager, Mock())
    assert server.start()
    monkeypatch.setattr(client, "get_socket_path", lambda: server.socket_path)
    monkeypatch.setattr(sys, "argv", "spkezy model use cohere-nano verbatim".split())
    with ThreadPoolExecutor() as pool:
        try:
            request = pool.submit(client.main)
            assert pool.submit(manager.wait_for_action).result(timeout=3)
            assert not request.done()
            for command in ("start", "toggle", "model use parakeet"):
                assert server._dispatch_command(command)["status"] == "error"
            manager.complete_switch()
            request.result(timeout=3)
            monkeypatch.setattr(sys, "argv", "spkezy model current".split())
            client.main()
            assert capsys.readouterr().out == "cohere-nano verbatim\n" * 2
        finally:
            manager.request_shutdown()
            server.cleanup()
