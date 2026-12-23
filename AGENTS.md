# spkezy

Local Linux dictation with Parakeet TDT v3 by default and optional Nemotron streaming.

## Setup and Usage

```bash
make setup             # Install CPU dependencies

# Daemon mode (recommended)
make daemon            # Start daemon
make shutdown          # Stop daemon

# Control the daemon
make toggle            # Toggle recording on/off
make status            # Check daemon state

# DEV
make chores            # Run all checks, fixes, tests
```

## Architecture

**Core files:**

```folder-structure
.
├── spkezy/
│   ├── __init__.py         # Package marker (empty)
│   ├── __main__.py         # CLI entrypoint (client + daemon wrapper)
│   ├── audio.py            # Audio input configuration
│   ├── capture.py          # PipeWire audio capture (pw-record subprocess)
│   ├── daemon.py           # Daemon loop, recording, transcription
│   ├── io.py               # Unix socket server + client send logic
│   ├── backends/           # Model loading and per-recording sessions
│   │   ├── parakeet.py     # Parakeet v3 (ONNX or NeMo)
│   │   ├── onnx_inference.py
│   │   ├── nemotron.py     # Local streaming server
│   │   └── transcribe_cpp.py # Ultra and Nano
│   ├── dictation.py        # Selection, vocabulary and spelling corrections
│   ├── output.py           # Output config + clipboard/autotype helpers
│   ├── postprocess.py      # LLM post-processing config + client
│   ├── runtime.py          # XDG paths + socket/config helpers
│   ├── stats.py            # Stats recording + rendering
│   └── sound.mp3           # UI feedback sound
├── Makefile                # Dev shortcuts (run, fix, typecheck)
├── pyproject.toml          # Packaging + tooling config
└── README.md               # Project overview + usage
```

**Key design:**

- State machine: idle → recording → transcribing → idle. Switch models only from idle via loading → idle.
- Unix socket IPC at `$XDG_RUNTIME_DIR/spkezy-daemon.sock`
- PipeWire (`pw-record`) captures 16kHz mono PCM audio
- Parakeet transcribes a temporary WAV after stop. Nemotron streams to a daemon-owned loopback server and publishes only final text after stop.
- For Nemotron setup, vocabulary and rollback, see the README streaming dictation section and `contrib/nemo-speech.nix`.
- Output to clipboard (pyperclip) with optional auto-type

**Dependencies:**

- Parakeet: ONNX Runtime or NeMo Toolkit and PyTorch (CPU or CUDA)
- Nemotron: websockets and the pinned NeMo-Speech.cpp CPU runtime
- Ultra and Nano: transcribe.cpp and Q8 weights from `contrib/dictation-models.nix`
- pyperclip, structlog, rich
- System: PipeWire (pw-record), notify-send, xclip/wl-clipboard

For comprehensive project context, see `openspec/project.md`.

## Development Notes

- Always run `make chores` (linting, formatting, typechecking, tests) before presenting results to the user
- Use Conventional Commit messages for any commits.
- Use properly typed Python.
- Use `pytest` for tests: mirror folder structure in `spkezy/`; use functions with descriptive names for tests,not classes, not doc-strings;
  - Be aware: we use `pytest-testmon` to cache tests, so we don't always run all the tests.
- Model downloads ~1-2GB on first run (cached at `~/.cache/huggingface/hub`)
- Daemon startup takes a few seconds

## OpenSpec

Run OpenSpec with `bunx @fission-ai/openspec@latest`. The generated skills use `openspec` as shorthand. Replace that command prefix at execution time. Keep generated files unchanged.

- **Plan:** For a proposal, new capability, breaking change, or significant architecture, performance, or security change, read the project context and relevant specs, then use `openspec-propose`. Run `bunx @fission-ai/openspec@latest validate <id> --strict` before presenting the proposal.
- **Apply:** Use `openspec-apply-change` after the user approves the plan.
- **Archive:** Use `openspec-archive-change` when asked to archive a completed change. Run `bunx @fission-ai/openspec@latest validate --specs --strict` afterward.
