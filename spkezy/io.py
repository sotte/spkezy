"""Unix socket control helpers for spkezy."""

from __future__ import annotations

import json
import socket
import sys
import threading
from concurrent.futures import Future
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from spkezy.dictation import DictationConfig


class DaemonState(Enum):
    IDLE = "idle"
    RECORDING = "recording"
    TRANSCRIBING = "transcribing"
    LOADING = "loading"


@dataclass
class ModelSwitch:
    config: DictationConfig
    reply: Future[dict[str, str]] = field(default_factory=Future)


class StateManager:
    """Thread-safe daemon state management."""

    def __init__(self, config: DictationConfig | None = None):
        self.startup = config or DictationConfig()
        self.current = self.startup
        self.pending: ModelSwitch | None = None
        self._state = DaemonState.IDLE
        self._lock = threading.Lock()
        self._shutdown_event = threading.Event()
        self._action_event = threading.Event()
        self._recording_stop_event = threading.Event()

    @property
    def state(self) -> DaemonState:
        with self._lock:
            return self._state

    def set_state(self, new_state: DaemonState) -> None:
        with self._lock:
            self._state = new_state

    def switch(self, model: str, style: str | None = None) -> dict[str, str]:
        try:
            target = self.startup.select(model, style)
        except ValueError as exc:
            return {"status": "error", "message": str(exc)}
        with self._lock:
            if self._state != DaemonState.IDLE or self.is_shutdown_requested():
                return {"status": "error", "message": "Switching requires an idle daemon"}
            if target == self.current:
                return {"status": "ok", "model": target.label}
            self._state = DaemonState.LOADING
            self.pending = request = ModelSwitch(target)
            self._action_event.set()
        while not self.is_shutdown_requested():
            try:
                return request.reply.result(timeout=0.1)
            except TimeoutError:
                continue
        return {"status": "error", "message": "Daemon shutting down"}

    def complete_switch(self, error: str | None = None, *, fatal: bool = False) -> None:
        with self._lock:
            request = self.pending
            assert request is not None
            self.pending = None
            if not fatal:
                self._state = DaemonState.IDLE
            if error is None:
                self.current = request.config
                request.reply.set_result({"status": "ok", "model": self.current.label})
            else:
                request.reply.set_result({"status": "error", "message": error})
            if fatal:
                self.request_shutdown()

    def request_shutdown(self):
        self._shutdown_event.set()

    def is_shutdown_requested(self) -> bool:
        return self._shutdown_event.is_set()

    def wait_for_action(self, timeout: float = 0.1) -> bool:
        """Wait for a reserved recording or model switch. Return False on shutdown."""
        while not self.is_shutdown_requested():
            if self._action_event.wait(timeout=timeout):
                self._action_event.clear()
                return True
        return False

    def recording_command(self, command: str) -> DaemonState | None:
        """Choose the toggle direction and reserve the transition under the same lock."""
        with self._lock:
            if self.is_shutdown_requested():
                return None
            if self._state == DaemonState.IDLE and command in ("start", "toggle"):
                self._recording_stop_event.clear()
                self._state = DaemonState.RECORDING
                self._action_event.set()
            elif self._state == DaemonState.RECORDING and command in ("stop", "toggle"):
                self._state = DaemonState.TRANSCRIBING
                self._recording_stop_event.set()
            else:
                return None
            return self._state

    def wait_for_stop(self, timeout: float = 0.1) -> bool:
        """Check if stop was requested. Returns True if stop requested."""
        if self._recording_stop_event.wait(timeout=timeout):
            self._recording_stop_event.clear()
            return True
        return False


def send_command(command: str, socket_path: Path) -> dict:
    """Send a command to the daemon and return the response."""
    if not socket_path.exists():
        print(
            f"❌ Daemon not running (socket not found at {socket_path})",
            file=sys.stderr,
        )
        print("   Start the daemon with: spkezy-daemon (or make daemon)", file=sys.stderr)
        sys.exit(1)

    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(str(socket_path))

        sock.sendall(command.encode() + b"\n")

        response_data = sock.recv(4096).decode().strip()
        sock.close()

        try:
            return json.loads(response_data)
        except json.JSONDecodeError:
            return {"status": "error", "message": "Invalid response from daemon"}

    except ConnectionRefusedError:
        print(f"❌ Could not connect to daemon at {socket_path}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


class UnixSocketServer:
    """Unix socket server for daemon control."""

    def __init__(self, socket_path: Path, state_manager: StateManager, log: Any):
        self.socket_path = socket_path
        self.state_manager = state_manager
        self.log = log
        self.sock: socket.socket | None = None

    def start(self) -> bool:
        """Set up and start the socket server."""
        if self.socket_path.exists():
            try:
                test_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                test_sock.connect(str(self.socket_path))
                test_sock.close()
                self.log.error("daemon_already_running", socket_path=str(self.socket_path))
                return False
            except ConnectionRefusedError:
                self.socket_path.unlink()
                self.log.info("removed_stale_socket", socket_path=str(self.socket_path))

        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(str(self.socket_path))
        self.sock.listen(5)

        self.log.info("socket_server_started", socket_path=str(self.socket_path))

        server_thread = threading.Thread(target=self._server_loop, daemon=True)
        server_thread.start()

        return True

    def _server_loop(self):
        """Accept connections and handle commands in separate threads."""
        assert self.sock is not None
        while not self.state_manager.is_shutdown_requested():
            try:
                self.sock.settimeout(0.5)
                client_sock, _ = self.sock.accept()
                threading.Thread(
                    target=self._handle_command, args=(client_sock,), daemon=True
                ).start()
            except TimeoutError:
                continue
            except Exception as e:
                if not self.state_manager.is_shutdown_requested():
                    self.log.error("socket_server_error", error=str(e))
                break

        self.log.info("socket_server_stopped")

    def _handle_command(self, client_socket):
        """Handle incoming command from client."""
        try:
            data = client_socket.recv(1024).decode().strip()
            if not data:
                return

            try:
                command = json.loads(data)
                cmd = command.get("action", "").lower()
            except json.JSONDecodeError:
                cmd = data.lower()

            self.log.debug("command_received", command=cmd)

            response = self._dispatch_command(cmd)
            client_socket.sendall((json.dumps(response) + "\n").encode())

        except Exception as e:
            self.log.error("command_handling_error", error=str(e))
            try:
                error_response = {"status": "error", "message": str(e)}
                client_socket.sendall((json.dumps(error_response) + "\n").encode())
            except Exception:
                pass
        finally:
            client_socket.close()

    def _dispatch_command(self, cmd: str) -> dict:
        """Dispatch command to appropriate handler."""
        current_state = self.state_manager.state

        if cmd == "model current":
            if current_state == DaemonState.LOADING:
                return {"status": "error", "message": "Model is loading"}
            return {"status": "ok", "model": self.state_manager.current.label}

        match cmd.split():
            case ["model", "use", name]:
                return self.state_manager.switch(name)
            case ["model", "use", name, style]:
                return self.state_manager.switch(name, style)

        if cmd in ("start", "stop", "toggle"):
            state = self.state_manager.recording_command(cmd)
            if state is None:
                return {
                    "status": "error",
                    "message": f"Cannot {cmd} while {self.state_manager.state.value}",
                }
            action = "started" if state == DaemonState.RECORDING else "stopped"
            self.log.info(f"command_{cmd}", action=action)
            response = {"status": "ok", "state": state.value}
            if cmd == "toggle":
                response["action"] = action
            return response

        if cmd == "status":
            return {"status": "ok", "state": current_state.value}

        if cmd == "shutdown":
            self.log.info("command_shutdown")
            self.state_manager.request_shutdown()
            return {"status": "ok", "message": "shutting down"}

        return {"status": "error", "message": f"Unknown command: {cmd}"}

    def cleanup(self):
        """Clean up socket resources."""
        if self.sock:
            self.sock.close()
        if self.socket_path.exists():
            self.socket_path.unlink()
        self.log.info("socket_cleanup_complete")
