#!/usr/bin/env python3
"""spkezy - Automatic Speech Recognition Daemon"""

import argparse
import logging
import signal
import subprocess
import sys
import tempfile
import time
import warnings
import wave
from collections.abc import Callable
from contextlib import ExitStack, nullcontext
from pathlib import Path
from typing import Any

import structlog

from spkezy import nemotron
from spkezy.audio import load_audio_config, resolve_capture_target
from spkezy.capture import (
    SAMPLE_RATE,
    check_pw_record_available,
    get_default_source_name,
    list_pipewire_sources,
    start_capture,
    stop_capture,
)
from spkezy.io import DaemonState, StateManager, UnixSocketServer
from spkezy.output import is_wayland_session, load_output_config
from spkezy.postprocess import load_postprocess_config, postprocess_transcript
from spkezy.runtime import get_socket_path, load_toml_config
from spkezy.stats import record_stats


########################################################################################
# CLI Arguments
def parse_arguments():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="spkezy daemon - keeps ASR model loaded, listens on Unix socket for commands.",
        epilog="""Examples:
  spkezy-daemon
  spkezy-daemon --debug
  spkezy-daemon --cpu
  spkezy-daemon --socket-path /tmp/spk.sock
""",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "-d",
        "--debug",
        action="store_true",
        help="Verbose diagnostics: device, timings, GPU memory",
    )
    parser.add_argument(
        "--cpu",
        action="store_true",
        help="Force CPU inference",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        help="Debug log file path (only used with --debug)",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List PipeWire audio sources and exit",
    )
    parser.add_argument(
        "--input-device",
        default=None,
        help="PipeWire source name, or 'auto'/'default' for system default",
    )
    parser.add_argument(
        "--socket-path",
        default=None,
        help=(
            "Unix socket path "
            "(default: $XDG_RUNTIME_DIR/spkezy-daemon.sock or /tmp/spkezy-daemon.sock)"
        ),
    )
    parser.add_argument(
        "--no-notifications",
        action="store_true",
        help="Disable desktop notifications",
    )
    return parser.parse_args()


########################################################################################
# Logging Configuration
EVENT_LABELS = {
    "config_loaded": "Loaded config",
    "config_not_found": "No config file found",
    "daemon_starting": "Starting daemon",
    "audio_input_mode": "Selected audio input mode",
    "model_download_required": "Model download required",
    "model_loading_start": "Loading speech model",
    "device_detected": "Detected compute device",
    "model_loaded": "Speech model loaded",
    "socket_server_started": "Started control socket",
    "daemon_ready": "Daemon ready",
    "recording_triggered": "Recording requested",
    "recording_started": "Recording started",
    "recording_stopped": "Recording stopped",
    "transcription_started": "Transcription started",
    "transcription_completed": "Transcription completed",
    "transcript": "Transcript ready",
    "copied_to_clipboard": "Copied transcript to clipboard",
    "auto_typed": "Auto-typed transcript",
    "ready_for_next_recording": "Ready for next recording",
    "daemon_stopped": "Daemon stopped",
}


def configure_external_library_logging(debug: bool) -> None:
    level = logging.WARNING if debug else logging.ERROR
    for logger_name in [
        "nemo_logger",
        "nemo",
        "lightning",
        "pytorch_lightning",
        "nv_one_logger",
    ]:
        logging.getLogger(logger_name).setLevel(level)


def add_human_readable_event(_, __, event_dict: dict[str, Any]) -> dict[str, Any]:
    event = event_dict.get("event")
    if not isinstance(event, str):
        return event_dict

    event_dict["event_code"] = event
    if event == "command_toggle":
        action = event_dict.get("action")
        event_dict["event"] = (
            "Toggle received: start recording"
            if action == "started"
            else "Toggle received: stop recording"
            if action == "stopped"
            else "Toggle received"
        )
        return event_dict

    event_dict["event"] = EVENT_LABELS.get(event, event.replace("_", " "))
    return event_dict


def configure_logging(debug: bool, log_file: str | None):
    """Configure structlog for console and optional file output."""
    configure_external_library_logging(debug)

    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        add_human_readable_event,
        # Use human-readable console output for stderr, JSON for file logging
        structlog.dev.ConsoleRenderer() if not log_file else structlog.processors.JSONRenderer(),
    ]

    # Set minimum log level
    min_level = logging.DEBUG if debug else logging.INFO

    # Determine output file
    output_file = sys.stderr
    if log_file:
        output_file = open(log_file, "w")  # noqa: SIM115
        # Note: File handle kept open for daemon lifetime, closed on process exit

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(min_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=output_file),
        cache_logger_on_first_use=True,
    )

    return structlog.get_logger()


def list_audio_devices():
    """List available PipeWire audio sources and exit."""
    default_source = get_default_source_name()
    sources = list_pipewire_sources()

    # Filter out monitor sources (they capture output, not input)
    input_sources = [s for s in sources if ".monitor" not in s["name"]]

    print(f"System default source: {default_source or 'unknown'}")
    print()
    print("PipeWire audio sources (* = default):")
    if not input_sources:
        print("  (none)")
        return

    for source in input_sources:
        marker = "*" if source["name"] == default_source else " "
        print(f"  {marker} {source['name']}  [{source['format']}]  {source['state']}")


def setup_signal_handlers(state_manager: StateManager):
    """Set up graceful shutdown on SIGINT/SIGTERM."""

    def signal_handler(signum, frame):
        state_manager.request_shutdown()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Suppress KeyboardInterrupt traceback
    def no_kbi_traceback(exc_type, exc, tb):
        if exc_type is KeyboardInterrupt:
            return
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = no_kbi_traceback


########################################################################################
# Notifications & Audio Feedback
def send_notification(title: str, message: str, enabled: bool = True, log=None):
    """Send desktop notification via notify-send."""
    if not enabled:
        return

    try:
        subprocess.run(
            ["notify-send", "-u", "normal", "-t", "2000", title, message],
            check=False,
            capture_output=True,
        )
        if log:
            log.debug("notification_sent", title=title, message=message)
    except Exception as e:
        if log:
            log.warning("notification_failed", error=str(e))


def send_error_notification(error: str, enabled: bool = True, log=None):
    """Send a visible notification for startup/runtime errors."""
    message = " ".join(error.split())
    max_length = 220
    if len(message) > max_length:
        message = f"{message[: max_length - 3]}..."
    send_notification("🥃 spkezy - Error", message or "Unknown error", enabled, log)


def play_sound(log=None):
    """Play sound.mp3 via paplay (non-blocking)."""
    try:
        sound_file = Path(__file__).parent / "sound.mp3"
        if not sound_file.exists():
            return

        subprocess.Popen(
            ["paplay", str(sound_file)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as e:
        if log:
            log.debug("sound_playback_failed", error=str(e))


def auto_type_text(text: str, delay_ms: int, log=None):
    """Auto-type text using wtype (Wayland)."""
    try:
        command = ["wtype"]
        if delay_ms > 0:
            command.extend(["-d", str(delay_ms)])
        command.append(text)
        subprocess.run(
            command,
            check=True,
            capture_output=True,
        )
        if log:
            log.info("auto_typed", length=len(text), delay_ms=delay_ms)
    except FileNotFoundError:
        if log:
            log.warning("wtype_not_found", message="install wtype package")
        raise
    except subprocess.CalledProcessError as e:
        if log:
            log.warning("wtype_failed", exit_code=e.returncode, stderr=e.stderr.decode())
        raise


########################################################################################
# Model Loading
MODEL_NAME = "nvidia/parakeet-tdt-0.6b-v3"
HF_MODEL_CACHE_DIR = Path.home() / ".cache/huggingface/hub/models--nvidia--parakeet-tdt-0.6b-v3"


def is_onnx_model_cached() -> bool:
    from spkezy.onnx_inference import is_onnx_cached

    return is_onnx_cached()


def is_nemo_model_cached() -> bool:
    snapshots_dir = HF_MODEL_CACHE_DIR / "snapshots"
    return snapshots_dir.exists() and any(path.is_file() for path in snapshots_dir.rglob("*"))


def load_model(force_cpu: bool, log: Any) -> tuple[Any, str]:
    """Load ASR model - uses ONNX cache if available, falls back to NeMo."""
    # Suppress warnings
    warnings.filterwarnings("ignore")

    # Try ONNX path first (much faster: ~4s vs ~30s)
    if is_onnx_model_cached():
        from spkezy.onnx_inference import load_onnx_model

        return load_onnx_model(log)

    # Fall back to NeMo
    log.info("model_loading_start", model=MODEL_NAME, backend="nemo")

    # Lazy imports - only load when actually starting daemon
    import nemo.collections.asr as nemo_asr
    import torch

    # Detect device
    use_cuda = torch.cuda.is_available() and not force_cpu
    device = "cuda" if use_cuda else "cpu"

    # Log device info
    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0)
        if use_cuda:
            cap = torch.cuda.get_device_capability()
            log.info(
                "device_detected",
                device="cuda",
                gpu=gpu_name,
                cuda_capability=f"{cap[0]}.{cap[1]}",
            )
        else:
            log.info(
                "device_detected",
                device="cpu",
                note="GPU available but using CPU (--cpu flag)",
                gpu=gpu_name,
            )
    else:
        log.info("device_detected", device="cpu", note="No CUDA GPU detected")

    # Load model
    t_start = time.perf_counter()
    model = nemo_asr.models.ASRModel.from_pretrained(MODEL_NAME)
    # Move to device
    model.to(device)
    model.eval()
    t_end = time.perf_counter()

    log.info("model_loaded", device=device, load_time_seconds=round(t_end - t_start, 1))

    return model, device


########################################################################################
# Audio Recording
def record_audio(
    state_manager: StateManager,
    on_chunk: Callable[[bytes], None],
    require_stop: bool = False,
    sample_rate: int = SAMPLE_RATE,
    capture_target: str | None = None,
    log: Any | None = None,
) -> bool:
    """Record audio via pw-record until stop event or shutdown."""
    try:
        proc = start_capture(sample_rate=sample_rate, target=capture_target, log=log)
    except Exception as e:
        if log:
            log.error("capture_start_failed", error=str(e))
        return False

    chunks = 0

    if log:
        log.info("recording_started", target=capture_target or "system-default")

    state_manager.set_state(DaemonState.RECORDING)

    try:
        while not state_manager.is_shutdown_requested():
            if state_manager.wait_for_stop(timeout=0):
                if log:
                    log.info("recording_stopped", chunks=chunks)
                break

            assert proc.stdout is not None
            chunk = proc.stdout.read(2048)
            if not chunk:
                if require_stop and not state_manager.wait_for_stop(timeout=0):
                    raise RuntimeError("Audio capture ended before stop. Dictation discarded.")
                break
            on_chunk(chunk)
            chunks += 1
    finally:
        remaining = stop_capture(proc, log=log)
    if state_manager.is_shutdown_requested():
        return False
    if remaining:
        on_chunk(remaining)
    return bool(chunks or remaining)


def save_audio_to_wav(audio_data: bytes, sample_rate: int = 16000) -> str:
    """Save audio data to temporary WAV file. Returns path."""
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)

    with wave.open(tmp.name, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(audio_data)

    return tmp.name


########################################################################################
# Transcription
def transcribe_audio(model, audio_path: str, device: str, log) -> str:
    """Transcribe audio file using NeMo model."""
    log.info("transcription_started")

    t_start = time.perf_counter()
    try:
        result = model.transcribe([audio_path], verbose=False)

        if isinstance(result, list) and len(result) > 0:
            first = result[0]
            transcript = getattr(first, "text", first if isinstance(first, str) else str(first))
        else:
            transcript = str(result)

        t_end = time.perf_counter()
        log.info(
            "transcription_completed",
            length=len(transcript),
            time_seconds=round(t_end - t_start, 3),
        )

        return transcript

    except Exception as e:
        log.error("transcription_failed", error=str(e))
        raise


def handle_transcript_output(
    transcript: str,
    post_clipboard_action: str,
    autotype_delay_ms: int,
    log,
):
    """Handle transcript output: copy to clipboard, then optional action."""
    copy_to_clipboard(transcript, log)

    if post_clipboard_action == "none":
        return

    if not is_wayland_session():
        log.warning("output_action_unsupported", action=post_clipboard_action)
        return

    if post_clipboard_action == "autotype":
        try:
            auto_type_text(transcript, autotype_delay_ms, log)
        except Exception as e:
            log.warning("auto_type_failed", error=str(e))
        return

    log.warning("output_action_invalid", action=post_clipboard_action)


def copy_to_clipboard(text: str, log):
    """Copy text to clipboard using pyperclip."""
    import pyperclip  # Lazy import

    try:
        pyperclip.copy(text)
        log.info("copied_to_clipboard", length=len(text))
    except Exception as e:
        log.warning("clipboard_failed", error=str(e))


########################################################################################
# MAIN
def main() -> int:
    with ExitStack() as stack:
        return _main(stack)


def _main(stack: ExitStack) -> int:
    startup_start = time.perf_counter()
    args = parse_arguments()

    # Fast path: list devices
    if args.list_devices:
        try:
            list_audio_devices()
            return 0
        except Exception as e:
            print(f"Error listing devices: {e}")
            return 1

    log = configure_logging(args.debug, args.log_file)
    socket_path = get_socket_path(args.socket_path)
    state_manager = StateManager()
    config_data = load_toml_config(log)
    postprocess_config = load_postprocess_config(log, data=config_data)
    try:
        output_config = load_output_config(log, data=config_data)
        audio_config = load_audio_config(log, data=config_data)
        vocabulary = nemotron.load_dictation_config(config_data)
    except ValueError as exc:
        error_message = str(exc)
        log.error("config_invalid", error=error_message)
        send_error_notification(error_message, not args.no_notifications, log)
        return 1

    setup_signal_handlers(state_manager)

    log.info("daemon_starting", version="3.0", socket_path=str(socket_path))

    # Verify pw-record is available before doing anything else
    try:
        check_pw_record_available()
    except RuntimeError as exc:
        error_message = str(exc)
        log.error("pw_record_not_found", error=error_message)
        send_error_notification(error_message, not args.no_notifications, log)
        return 1

    selected_input_device = (
        args.input_device if args.input_device is not None else audio_config.input_device
    )
    capture_target = resolve_capture_target(selected_input_device, log=log)
    default_source = get_default_source_name()
    input_description = capture_target or default_source or "system-default"

    if vocabulary is not None:
        loading_message = "Loading Nemotron (CPU)..."
    elif is_onnx_model_cached():
        loading_message = "Loading speech model..."
    elif is_nemo_model_cached():
        loading_message = "Loading speech model (NeMo backend)..."
    else:
        loading_message = (
            "First run: downloading ~2.5GB speech model. "
            "Daemon will be ready when download finishes."
        )
        log.info(
            "model_download_required",
            model=MODEL_NAME,
            cache_dir=str(HF_MODEL_CACHE_DIR),
            size="~2.5GB",
        )

    send_notification(
        "🥃 spkezy - Loading Model",
        loading_message,
        not args.no_notifications,
        log,
    )

    try:
        if vocabulary is None:
            model, device = load_model(args.cpu, log)
        else:
            model = stack.enter_context(nemotron.serve(vocabulary.boost))
            device = "cpu"
            log.info("model_loaded", backend="nemotron", device=device)
    except Exception as e:
        error_message = str(e)
        log.error("model_load_failed", error=error_message)
        send_error_notification(error_message, not args.no_notifications, log)
        return 1

    # Start socket server
    socket_server = UnixSocketServer(socket_path, state_manager, log)
    if not socket_server.start():
        return 1

    send_notification(
        "🥃 spkezy - Ready",
        f"Model loaded on {device}; input: {input_description}",
        not args.no_notifications,
        log,
    )

    startup_seconds = round(time.perf_counter() - startup_start, 1)
    log.info(
        "daemon_ready",
        startup_seconds=startup_seconds,
        commands=["start", "stop", "toggle", "status", "shutdown"],
        capture_target=capture_target,
        input_description=input_description,
        sample_rate=SAMPLE_RATE,
    )

    # Main loop
    try:
        while not state_manager.is_shutdown_requested():
            # Wait for start command
            if not state_manager.wait_for_start():
                break

            log.info("recording_triggered")
            send_notification(
                "🥃 spkezy - Recording",
                "Listening...",
                not args.no_notifications,
                log,
            )
            play_sound(log)

            # Track recording start time for stats
            recording_start_time = time.perf_counter()

            try:
                frames: list[bytes] = []
                session = model.stream() if isinstance(model, nemotron.Nemotron) else nullcontext()
                with session as stream:
                    recorded = record_audio(
                        state_manager,
                        stream.send if stream is not None else frames.append,
                        require_stop=stream is not None,
                        capture_target=capture_target,
                        log=log,
                    )
                    if not recorded:
                        state_manager.set_state(DaemonState.IDLE)
                        continue

                    state_manager.set_state(DaemonState.TRANSCRIBING)
                    stopped = time.perf_counter()
                    recording_duration_ms = int((stopped - recording_start_time) * 1000)
                    send_notification(
                        "🥃 spkezy - Transcribing",
                        "Processing audio",
                        not args.no_notifications,
                        log,
                    )
                    play_sound(log)
                    if stream is not None:
                        transcript = stream.finish()
                    else:
                        temp_path = save_audio_to_wav(b"".join(frames))
                        try:
                            transcript = transcribe_audio(model, temp_path, device, log)
                        finally:
                            Path(temp_path).unlink(missing_ok=True)

                if not transcript.strip():
                    state_manager.set_state(DaemonState.IDLE)
                    continue
                transcript = postprocess_transcript(transcript, postprocess_config, log)
                if vocabulary is not None:
                    transcript = vocabulary.correct(transcript)
                transcription_duration_ms = int((time.perf_counter() - stopped) * 1000)
            except Exception as exc:
                log.error("transcription_error", error=str(exc))
                send_error_notification(str(exc), not args.no_notifications, log)
                state_manager.set_state(DaemonState.IDLE)
                continue

            if state_manager.is_shutdown_requested():
                break

            # Output
            play_sound(log)
            log.info("transcript", text=transcript)

            # Notification with preview
            preview = transcript[:80] + "..." if len(transcript) > 80 else transcript
            send_notification(
                "🥃 spkezy - Transcription Complete",
                preview,
                not args.no_notifications,
                log,
            )

            # Handle output (auto-type or clipboard)
            handle_transcript_output(
                transcript,
                post_clipboard_action=output_config.post_clipboard_action,
                autotype_delay_ms=output_config.autotype_delay_ms,
                log=log,
            )

            # Record stats
            try:
                record_stats(
                    recording_duration_ms=recording_duration_ms,
                    transcription_duration_ms=transcription_duration_ms,
                    transcript=transcript,
                    compute_device=device,
                    audio_input_device=input_description,
                )
            except Exception as e:
                log.warning("stats_recording_failed", error=str(e))

            # Return to idle
            state_manager.set_state(DaemonState.IDLE)
            log.info("ready_for_next_recording")

    except KeyboardInterrupt:
        pass
    finally:
        # Cleanup
        socket_server.cleanup()
        log.info("daemon_stopped")

    return 0


if __name__ == "__main__":
    sys.exit(main())
