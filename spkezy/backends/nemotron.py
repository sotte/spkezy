"""Local NeMo-Speech.cpp server and one WebSocket per dictation."""

import json
import secrets
import socket
import struct
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from websockets.sync.client import connect
from websockets.sync.connection import Connection

from spkezy.audio import SAMPLE_RATE
from spkezy.runtime import get_data_dir


class Dictation:
    def __init__(self, ws: Connection):
        self.ws = ws
        self.parts: list[str] = []

    def send(self, pcm: bytes) -> None:
        self.ws.send(pcm)
        # Drain partials during capture so the receive queue cannot fill.
        while True:
            try:
                event = _receive(self.ws, 0)
            except TimeoutError:
                return
            self._collect(event)

    def finish(self) -> str:
        self.ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        deadline = time.monotonic() + 15
        while (remaining := deadline - time.monotonic()) > 0:
            event = _receive(self.ws, remaining)
            if event["type"] == "input_audio_buffer.committed":
                return " ".join(self.parts).strip()
            self._collect(event)
        raise TimeoutError("Nemotron transcription timed out")

    def _collect(self, event: dict[str, Any]) -> None:
        if event["type"] == "conversation.item.input_audio_transcription.completed":
            self.parts.append(event["transcript"].strip())


@dataclass
class Nemotron:
    device = "cpu"
    process: subprocess.Popen[bytes]
    port: int
    key: str
    boost: dict[str, float]

    @contextmanager
    def session(self) -> Iterator[Dictation]:
        if self.process.poll() is not None:
            raise RuntimeError("NeMo-Speech.cpp exited. Restart spkezy.")
        with connect(
            f"ws://127.0.0.1:{self.port}/v1/audio/transcriptions/realtime",
            additional_headers={"Authorization": f"Bearer {self.key}"},
            proxy=None,
            open_timeout=3,
            close_timeout=1,
            compression=None,
        ) as ws:
            # Bound blocked writes without timing out the background receiver.
            ws.socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("@ll", 3, 0))
            _expect(ws, "session.created")
            session: dict[str, Any] = {"language": "auto", "sample_rate": SAMPLE_RATE}
            if self.boost:
                session["speech_contexts"] = [
                    {"phrases": [phrase], "boost": weight} for phrase, weight in self.boost.items()
                ]
            ws.send(json.dumps({"type": "session.update", "session": session}))
            _expect(ws, "session.updated")
            yield Dictation(ws)


def installation_paths() -> tuple[Path, Path]:
    root = get_data_dir() / "nemotron"
    binary = root / "bin/nemo-speech"
    model = root / "model.gguf"
    if not binary.is_file() or not model.is_file():
        raise FileNotFoundError(f"Missing Nemotron installation in {root}. See README.md.")
    return binary, model


@contextmanager
def serve(boost: dict[str, float]) -> Iterator[Nemotron]:
    binary, model = installation_paths()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_urlsafe()
    command = [
        str(binary),
        "serve",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--api-key",
        key,
        "--no-ui",
        "--backend",
        "cpu",
        "--asr-model",
        str(model),
        "--asr.streaming.rnnt_right_context",
        "6",
    ]
    with subprocess.Popen(command) as process:
        try:
            server = Nemotron(process, port, key, boost)
            deadline = time.monotonic() + 30
            while True:
                try:
                    with server.session():
                        break
                except ConnectionRefusedError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("NeMo-Speech.cpp startup timed out") from None
                    time.sleep(0.1)
            yield server
        finally:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()


def _expect(ws: Connection, expected: str) -> None:
    if _receive(ws, 3)["type"] != expected:
        raise RuntimeError(f"Expected {expected} from NeMo-Speech.cpp")


def _receive(ws: Connection, timeout: float) -> dict[str, Any]:
    event = json.loads(ws.recv(timeout=timeout))
    if event["type"] == "error":
        raise RuntimeError(event.get("message", "Nemotron recognition failed"))
    return event
