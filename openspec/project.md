# Project Context

## Purpose
spkezy provides local Linux dictation. Parakeet TDT v3 is the default. Nemotron 3.5 ASR Streaming 0.6B, Parakeet Ultra and Cohere Nano are opt-in. The daemon keeps the selected model warm.

The name "spkezy" stands for "Speakeasy" - because speech should be easy.

**Key Goals:**
- Zero-cost, offline speech-to-text for everyday use
- Fast iteration cycle: hotkey → speak → transcribe → paste
- Integration with existing workflows (clipboard, auto-type, desktop notifications)

## Tech Stack

### Core Technologies
- **Python 3.11+** - Primary language
- **NVIDIA NeMo Toolkit** (`nemo_toolkit[asr]`) - ASR model framework
- **PyTorch** - Backend for inference (CPU or CUDA 12.1 builds)
- **ONNX Runtime** - Optional cached Parakeet inference
- **NeMo-Speech.cpp and websockets** - Local CPU streaming with Nemotron
- **pyperclip** - Clipboard integration (xclip/wl-clipboard backends)
- **structlog** - Structured logging
- **rich** - Terminal UI (spinners, formatted output)

### System Dependencies
- PipeWire (`pw-record`) - Microphone capture
- notify-send (libnotify) - Desktop notifications
- xclip/wl-clipboard - X11/Wayland clipboard support

### Build & Development Tools
- **uv** - Fast Python package installer and virtual environment manager
- **ruff** - Linter and formatter (replaces flake8, black, isort)
- **ty** - Type checker
- **Make** - Task automation (Makefile)

## Project Conventions

### Code Style
- **Line length**: 100 characters (configured in pyproject.toml)
- **Target version**: Python 3.11
- **Linting**: Ruff with rules E (pycodestyle errors), F (pyflakes), I (isort), N (pep8-naming), W (warnings), UP (pyupgrade)
- **Type checking**: ty with default settings
- **Formatting**: Ruff formatter (auto-applied via `make fix`)
- **Function names**: Long and descriptive to make code self-documenting; avoid abbreviations
- **Comments**: Preserve existing comments unless provably false; add new comments only when they add value beyond obvious code behavior; avoid temporal context ("after refactor", "new implementation")
- **Naming**: Evergreen names only (no "new", "improved", "enhanced" prefixes)
- **Bash scripts**: Use `#!/usr/bin/env bash` shebang

### Architecture Patterns

**Operational Modes:**
1. **One-shot mode** (deprecated, removed) - Previously loaded model per invocation
2. **Daemon mode** (`spkezy/daemon.py`, primary) - Long-running process with IPC

**Daemon Architecture:**
- **State machine**: idle → recording → transcribing → idle. Model switches use idle → loading → idle.
- **IPC**: Unix socket at `$XDG_RUNTIME_DIR/spkezy-daemon.sock` (Linux-only, no Windows native support)
- **Protocol**: Plain text commands and JSON responses over a Unix socket
- **Threading**: Command handler thread + main thread for model operations
- **Output silencing**: Selective stdout/stderr redirection to suppress verbose PyTorch/NeMo logs during normal operation
- **Output**: Final transcript → optional LLM cleanup → shared spelling replacements → clipboard and optional Wayland auto-type

**Key Design Principles:**
- YAGNI (You Aren't Gonna Need It) - Build only what's needed now
- Simple over complex - Prefer clear, maintainable solutions over clever optimizations
- Readability counts - Follow Zen of Python
- Local speech recognition. LLM cleanup is an explicit opt-in.

### Testing Strategy
- **Checks**: `make chores` runs Ruff, ty and pytest with testmon. `make test-all` runs all tests.
- **Manual integration testing**: Use `make daemon` + `make toggle` for end-to-end workflow validation
- **Device testing**: `make list-devices` to enumerate audio inputs and test hardware compatibility
- **Backend tests**: `tests/backends/test_nemotron.py` and `tests/test_daemon.py` cover streaming without loading weights.

### Git Workflow
- **Commit format**: Conventional Commits (e.g., `feat:`, `fix:`, `chore:`, `refactor:`)
- **Critical rule**: NEVER use `--no-verify` when committing (enforced in global CLAUDE.md)
- **Main branch**: `main`

## Domain Context

### Speech Recognition (ASR)
- **Parakeet**: Use the cached ONNX model if available, otherwise NeMo. Buffer audio until stop.
- **Ultra and Nano**: Buffer PCM in memory for transcribe.cpp on CPU. Use Ultra phrase hints or Nano clean/verbatim style. Install Q8 weights under `$XDG_DATA_HOME/spkezy/models`.
- **Nemotron**: The daemon owns the local NeMo-Speech.cpp server. Each recording has its own WebSocket. Send phrase weights before PCM. Flush on stop. Never publish partial text.
- **Audio format**: 16 kHz mono signed PCM16 from PipeWire.
- **Setup**: See README.md for the pinned Nix build and TOML settings.

### Linux Desktop Integration
- **Notification system**: Uses `notify-send` for recording state feedback
- **Clipboard**: Cross-platform via pyperclip (xclip for X11, wl-paste/wl-copy for Wayland)
- **Auto-type**: `wtype` on Wayland
- **Hotkey binding**: Delegates to window manager (e.g., Hyprland with `bind = SUPER, R, exec, ...`)

### IPC Protocol
Commands sent to daemon via Unix socket:
- `start` - Begin recording (idle → recording)
- `stop` - End recording and transcribe (recording → transcribing → idle)
- `toggle` - Start if idle, stop if recording
- `status` - Query current state (idle/recording/transcribing/loading)
- `model current` / `model use <name> [clean|verbatim]` - Inspect the runtime selection or switch while idle without changing startup configuration
- `shutdown` - Gracefully terminate daemon

Responses: JSON with `{"status": "ok"}` or error details

## Important Constraints

### Platform Support
- **Supported**: Linux with PipeWire. The bundled streaming derivation targets x86-64 NixOS.
- **Not supported**: Windows native (no NeMo wheels), macOS (no NeMo wheels), Unix socket IPC is POSIX-only
- **Architecture**: x86_64 only (NeMo/PyTorch wheel availability)

### Hardware Requirements
- **CPU mode**: Any x86_64 CPU, ~2-4GB RAM, slow cold start (~20-40s)
- **GPU mode**: NVIDIA GPU with CUDA 12.1 support, ~4-6GB VRAM, faster cold start (~5-15s)
- **Microphone**: PipeWire source

### Security & Privacy
- Recognition runs locally. Optional LLM cleanup sends text to the configured provider.
- Parakeet uses a temporary WAV. Nemotron sends PCM to loopback without a WAV.
- Transcript logging and storage contain dictated text. See README.md for storage settings.

### Development Environment
- **System audio**: Requires `pw-record` on PATH
- **Python version**: Locked to 3.11+ (NeMo compatibility)
- **Virtual environment**: Required (uv-managed .venv)

## External Dependencies

### Hugging Face Hub
- **Purpose**: Model download and caching
- **Model IDs**: `nvidia/parakeet-tdt-0.6b-v3` and `nvidia/nemotron-3.5-asr-streaming-0.6b`
- **Model locations**: Parakeet uses Hugging Face or the ONNX cache. Nemotron uses `$XDG_DATA_HOME/spkezy/nemotron` (default `~/.local/share/spkezy/nemotron`).
- **Network requirement**: First run only; offline thereafter

### System Audio Stack
- **PipeWire**: capture and device selection
- **Hardware access**: Requires microphone permissions (usually automatic on desktop Linux)

### Desktop Environment
- **notify-send**: Desktop notifications (optional, degrades gracefully if missing)
- **xclip/wl-clipboard**: Clipboard access (required for primary workflow)
- **wtype**: Optional Wayland auto-type

### Python Package Indexes
- **PyPI**: Default for most packages
- **PyTorch wheels**: Custom indexes for CPU (`download.pytorch.org/whl/cpu`) and CUDA (`download.pytorch.org/whl/cu121`)
- **Index selection**: Controlled via `pyproject.toml` with uv index configuration
