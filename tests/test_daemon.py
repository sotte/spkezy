from __future__ import annotations

import argparse
import logging
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from spkezy import daemon
from spkezy.audio import AudioConfig
from spkezy.backends import nemotron, parakeet
from spkezy.dictation import DictationConfig
from spkezy.io import ModelSwitch, StateManager
from spkezy.output import OutputConfig
from spkezy.postprocess import PostprocessConfig

pytestmark = pytest.mark.unit


class FakeLog:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    def info(self, event: str, **kwargs):
        self.events.append((event, kwargs))

    def warning(self, event: str, **kwargs):
        self.events.append((event, kwargs))

    def error(self, event: str, **kwargs):
        self.events.append((event, kwargs))

    def debug(self, event: str, **kwargs):
        self.events.append((event, kwargs))


class FakeStateManager:
    pending = None

    def request_shutdown(self):
        return None

    def wait_for_action(self):
        return False

    def is_shutdown_requested(self):
        return False


class FakeSocketServer:
    def __init__(self, socket_path, state_manager, log):
        self.socket_path = socket_path
        self.state_manager = state_manager
        self.log = log
        self.cleaned_up = False

    def start(self):
        return True

    def cleanup(self):
        self.cleaned_up = True


def make_args(*, input_device=None, no_notifications=True):
    return argparse.Namespace(
        debug=False,
        cpu=False,
        log_file=None,
        list_devices=False,
        input_device=input_device,
        socket_path=None,
        no_notifications=no_notifications,
    )


def setup_main_dependencies(monkeypatch, args):
    fake_log = FakeLog()
    monkeypatch.setattr(daemon, "parse_arguments", lambda: args)
    monkeypatch.setattr(daemon, "configure_logging", lambda debug, log_file: fake_log)
    monkeypatch.setattr(daemon, "get_socket_path", lambda override=None: Path("/tmp/test.sock"))
    monkeypatch.setattr(daemon, "StateManager", lambda config: FakeStateManager())
    monkeypatch.setattr(daemon, "UnixSocketServer", FakeSocketServer)
    monkeypatch.setattr(daemon, "setup_signal_handlers", lambda state_manager: None)
    monkeypatch.setattr(daemon, "send_notification", lambda *args, **kwargs: None)
    monkeypatch.setattr(daemon, "play_sound", lambda *args, **kwargs: None)
    monkeypatch.setattr(daemon, "load_toml_config", lambda log=None: {})
    monkeypatch.setattr(
        daemon,
        "load_postprocess_config",
        lambda log=None, data=None: PostprocessConfig(),
    )
    monkeypatch.setattr(
        daemon,
        "load_output_config",
        lambda log=None, data=None: OutputConfig(),
    )
    monkeypatch.setattr(daemon, "check_pw_record_available", lambda: None)
    monkeypatch.setattr(daemon, "get_default_source_name", lambda: "alsa_input.usb-FIFINE-00")
    monkeypatch.setattr(parakeet, "is_onnx_model_cached", lambda: False)
    monkeypatch.setattr(parakeet, "is_nemo_model_cached", lambda: True)
    return fake_log


@pytest.mark.parametrize("failure", [None, "disconnect", "eof", "blank", "shutdown", "capture"])
def test_nemotron_uses_only_complete_turns_and_returns_to_idle(
    monkeypatch: pytest.MonkeyPatch, failure: str | None
) -> None:
    setup_main_dependencies(monkeypatch, make_args())
    manager = MagicMock()
    manager.is_shutdown_requested.return_value = False
    manager.pending = None
    manager.wait_for_action.side_effect = [True, False]
    manager.wait_for_stop.side_effect = [False, False, False] if failure == "eof" else [False, True]
    capture = MagicMock()
    monkeypatch.setattr(daemon, "read_chunk", MagicMock(side_effect=[b"audio", b""]))
    config = {
        "dictation": {
            "backend": "nemotron",
            "phrases": ["Hormus"],
            "replacements": {"homus": "Hormus"},
        }
    }
    model = MagicMock(spec=nemotron.Nemotron)
    stream = MagicMock()
    if failure == "shutdown":
        stream.send.side_effect = lambda _: setattr(
            manager.is_shutdown_requested, "return_value", True
        )
    model.session.return_value = nullcontext(stream)
    if failure == "disconnect":
        stream.finish.side_effect = ConnectionError("disconnected")
    else:
        stream.finish.return_value = "  " if failure == "blank" else "Homus"
    serve = MagicMock(return_value=nullcontext(model))
    output = MagicMock()
    stats = MagicMock()
    monkeypatch.setattr(daemon, "StateManager", lambda config: manager)
    monkeypatch.setattr(daemon, "load_toml_config", lambda log: config)
    monkeypatch.setattr(nemotron, "serve", serve)
    start = MagicMock(return_value=capture)
    if failure == "capture":
        start.side_effect = OSError("no input")
    monkeypatch.setattr(daemon, "start_capture", start)
    monkeypatch.setattr(daemon, "stop_capture", lambda *args, **kwargs: b"tail")
    monkeypatch.setattr(daemon, "handle_transcript_output", output)
    monkeypatch.setattr(daemon, "record_stats", stats)

    assert daemon.main() == 0
    serve.assert_called_once_with({"Hormus": 1})
    expected = [b"audio"] if failure in ("eof", "shutdown") else [b"audio", b"tail"]
    if failure == "capture":
        expected = []
    assert [call.args[0] for call in stream.send.call_args_list] == expected
    if failure in ("eof", "capture", "shutdown"):
        stream.finish.assert_not_called()
    manager.set_state.assert_called_with(daemon.DaemonState.IDLE)
    if failure:
        output.assert_not_called()
        stats.assert_not_called()
    else:
        output.assert_called_once()
        assert output.call_args.args == ("Hormus",)
        stats.assert_called_once()


def test_stop_after_stalled_capture_discards_empty_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = StateManager()
    manager.recording_command("start")
    capture = MagicMock()
    monkeypatch.setattr(daemon, "start_capture", lambda **kwargs: capture)
    monkeypatch.setattr(daemon, "stop_capture", MagicMock(return_value=b""))

    def stall(proc: object) -> None:
        assert manager.recording_command("stop") == daemon.DaemonState.TRANSCRIBING

    monkeypatch.setattr(daemon, "read_chunk", stall)
    send = MagicMock()
    assert not daemon.record_audio(manager, send)
    send.assert_not_called()


@pytest.mark.parametrize("model", ["parakeet", "nemotron"])
def test_corrections_follow_cleanup_and_precede_output_and_stats(
    monkeypatch: pytest.MonkeyPatch, model: str
) -> None:
    setup_main_dependencies(monkeypatch, make_args())
    manager = MagicMock()
    manager.is_shutdown_requested.return_value = False
    manager.pending = None
    manager.wait_for_action.side_effect = [True, False]
    monkeypatch.setattr(daemon, "StateManager", lambda config: manager)
    config = {"dictation": {"model": model, "replacements": {"alias": "name", "name": "wrong"}}}
    monkeypatch.setattr(daemon, "load_toml_config", lambda log: config)
    backend = MagicMock()
    session = MagicMock()
    session.finish.return_value = "raw"
    backend.session.return_value = nullcontext(session)
    monkeypatch.setattr(daemon, "load_backend", lambda *args: nullcontext(backend))
    monkeypatch.setattr(daemon, "record_audio", lambda *args, **kwargs: True)
    cleanup = MagicMock(return_value="Alias")
    output, stats = MagicMock(), MagicMock()
    monkeypatch.setattr(daemon, "postprocess_transcript", cleanup)
    monkeypatch.setattr(daemon, "handle_transcript_output", output)
    monkeypatch.setattr(daemon, "record_stats", stats)
    assert daemon.main() == 0
    assert cleanup.call_args.args[0] == "raw"
    assert output.call_args.args == ("name",)
    assert stats.call_args.kwargs["transcript"] == "name"


@pytest.mark.parametrize("failures", [0, 1, 2])
def test_switch_releases_model_and_recovers_or_stops(
    monkeypatch: pytest.MonkeyPatch, failures: int
) -> None:
    setup_main_dependencies(monkeypatch, make_args())
    manager = StateManager()
    target = manager.startup.select("cohere-nano", "verbatim")
    request = ModelSwitch(target)
    manager.pending = request
    monkeypatch.setattr(manager, "wait_for_action", MagicMock(side_effect=[True, False]))
    monkeypatch.setattr(daemon, "StateManager", lambda config: manager)
    monkeypatch.setattr(daemon, "check_installation", lambda config: None)
    events = []

    @contextmanager
    def load(config: DictationConfig, cpu: bool, log: FakeLog) -> Iterator[MagicMock]:
        events.append("load " + config.label)
        if len(events) == 3 and failures:
            raise RuntimeError("load error")
        if len(events) == 4 and failures == 2:
            raise RuntimeError("restore error")
        try:
            yield MagicMock(device="cpu")
        finally:
            events.append("close " + config.label)

    monkeypatch.setattr(daemon, "load_backend", load)
    assert daemon.main() == int(failures == 2)
    assert events[:3] == ["load parakeet", "close parakeet", "load cohere-nano verbatim"]
    response = request.reply.result(timeout=1)
    if failures:
        assert "load error" in response["message"]
        assert events[3] == "load parakeet"
        assert ("restore error" in response["message"]) == (failures == 2)
        assert manager.is_shutdown_requested() == (failures == 2)
        assert manager.current == manager.startup
    else:
        assert response == {"status": "ok", "model": target.label}
        assert manager.current == target
        assert StateManager(manager.startup).current.model == "parakeet"
        assert events[-1] == "close cohere-nano verbatim"


def test_main_exits_when_pw_record_not_found(monkeypatch):
    args = make_args()
    setup_main_dependencies(monkeypatch, args)
    monkeypatch.setattr(
        daemon,
        "load_audio_config",
        lambda log=None, data=None: AudioConfig(input_device="auto"),
    )
    monkeypatch.setattr(
        daemon,
        "check_pw_record_available",
        lambda: (_ for _ in ()).throw(RuntimeError("pw-record not found")),
    )

    model_load_called = False

    def fake_load_model(force_cpu, log):
        nonlocal model_load_called
        model_load_called = True
        return object(), "cpu"

    monkeypatch.setattr(parakeet, "load_model", fake_load_model)

    result = daemon.main()

    assert result == 1
    assert model_load_called is False


def test_main_uses_auto_capture_target_by_default(monkeypatch):
    args = make_args()
    setup_main_dependencies(monkeypatch, args)
    monkeypatch.setattr(
        daemon,
        "load_audio_config",
        lambda log=None, data=None: AudioConfig(input_device="auto"),
    )

    call_order: list[str] = []

    def fake_load_model(force_cpu, log):
        call_order.append("load_model")
        return object(), "cpu"

    monkeypatch.setattr(parakeet, "load_model", fake_load_model)

    result = daemon.main()

    assert result == 0
    assert "load_model" in call_order


def test_main_cli_input_device_overrides_config(monkeypatch):
    args = make_args(input_device="alsa_input.usb-C920-02.analog-stereo")
    setup_main_dependencies(monkeypatch, args)
    monkeypatch.setattr(
        daemon,
        "load_audio_config",
        lambda log=None, data=None: AudioConfig(input_device="auto"),
    )

    resolve_calls: list[str] = []
    original_resolve = daemon.resolve_capture_target

    def tracking_resolve(device_spec, log=None):
        resolve_calls.append(device_spec)
        return original_resolve(device_spec, log=log)

    monkeypatch.setattr(daemon, "resolve_capture_target", tracking_resolve)
    monkeypatch.setattr(parakeet, "load_model", lambda force_cpu, log: (object(), "cpu"))

    result = daemon.main()

    assert result == 0
    assert resolve_calls == ["alsa_input.usb-C920-02.analog-stereo"]


def test_main_notifies_when_nemo_model_must_be_downloaded(monkeypatch):
    args = make_args(no_notifications=False)
    setup_main_dependencies(monkeypatch, args)
    monkeypatch.setattr(
        daemon,
        "load_audio_config",
        lambda log=None, data=None: AudioConfig(input_device="auto"),
    )
    monkeypatch.setattr(parakeet, "is_nemo_model_cached", lambda: False)

    notifications: list[tuple[str, str, bool]] = []

    def fake_send_notification(title: str, message: str, enabled: bool = True, log=None):
        notifications.append((title, message, enabled))

    monkeypatch.setattr(daemon, "send_notification", fake_send_notification)
    monkeypatch.setattr(parakeet, "load_model", lambda force_cpu, log: (object(), "cpu"))

    result = daemon.main()

    assert result == 0
    assert notifications[0] == (
        "🥃 spkezy - Loading Model",
        "First run: downloading ~2.5GB speech model. Daemon will be ready when download finishes.",
        True,
    )


def test_configure_external_library_logging_defaults_to_error():
    logger = logging.getLogger("nv_one_logger")
    previous_level = logger.level
    try:
        daemon.configure_external_library_logging(debug=False)
        assert logger.level == logging.ERROR
    finally:
        logger.setLevel(previous_level)


def test_add_human_readable_event_rewrites_known_event():
    event = daemon.add_human_readable_event(None, None, {"event": "daemon_ready"})

    assert event["event"] == "Daemon ready"
    assert event["event_code"] == "daemon_ready"


def test_add_human_readable_event_rewrites_toggle_action():
    event = daemon.add_human_readable_event(
        None,
        None,
        {"event": "command_toggle", "action": "started"},
    )

    assert event["event"] == "Toggle received: start recording"
    assert event["event_code"] == "command_toggle"


def test_main_sends_error_notification_when_pw_record_missing(monkeypatch):
    args = make_args(no_notifications=False)
    setup_main_dependencies(monkeypatch, args)
    monkeypatch.setattr(
        daemon,
        "load_audio_config",
        lambda log=None, data=None: AudioConfig(input_device="auto"),
    )
    monkeypatch.setattr(
        daemon,
        "check_pw_record_available",
        lambda: (_ for _ in ()).throw(RuntimeError("pw-record not found")),
    )

    notifications: list[tuple[str, bool]] = []

    def fake_send_error_notification(error: str, enabled: bool = True, log=None):
        notifications.append((error, enabled))

    monkeypatch.setattr(daemon, "send_error_notification", fake_send_error_notification)

    result = daemon.main()

    assert result == 1
    assert notifications == [("pw-record not found", True)]


def test_send_error_notification_truncates_message(monkeypatch):
    sent: list[tuple[str, str, bool]] = []

    def fake_send_notification(title: str, message: str, enabled: bool = True, log=None):
        sent.append((title, message, enabled))

    monkeypatch.setattr(daemon, "send_notification", fake_send_notification)

    daemon.send_error_notification("x" * 400, enabled=True)

    assert sent[0][0] == "🥃 spkezy - Error"
    assert sent[0][2] is True
    assert sent[0][1].endswith("...")
    assert len(sent[0][1]) == 220
