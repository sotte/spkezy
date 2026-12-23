# `spkezy` - automatic speech recognition (ASR) for Linux on your computer

**spkezy** (speakeasy) is a local dictation tool for Linux.
[Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3)
transcribes after you stop. The optional
[Nemotron 3.5 ASR Streaming 0.6B](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b)
backend transcribes while you speak and delivers the result when you stop.
You can also use Parakeet Ultra or Cohere Nano for local CPU dictation.

> This project is [home cooked software](https://www.robinsloan.com/notes/home-cooked-app/).
> But of course, you are free to use it as you wish.
> You might even like it.

**Features**:

- CPU or GPU dictation with Parakeet (default)
- Optional CPU streaming with phrase boosts and spelling corrections
- 🧠 Always-ready daemon keeps the model warm for low latency
- ⌨️ One-command start/stop toggle for quick dictation
- 📋 Copies transcripts to your clipboard (optional auto-type)
- 🧽 Optional LLM cleanup for smoother text
- 📊 Lightweight usage stats and activity heatmap
- 📝 Configurable transcript storage for easy retrieval

## Getting Started

```bash
# Install dependencies
uv sync

# Start one daemon in a separate terminal
uv run spkezy-daemon

# Start recording
uv run spkezy toggle
# Stop recording and copy the result to the clipboard
uv run spkezy toggle
```

### Faster startup with ONNX (optional)

By default, `spkezy-daemon` can still fall back to the original NeMo loading path.
For much faster daemon startup, export the model to ONNX once:

```bash
make export-onnx
```

This creates a local cache in `~/.cache/spkezy/onnx_consolidated/` and reduces
startup from roughly **30s to ~4s** on CPU while keeping transcription quality aligned
with the NeMo path.

### Switch models without restarting

```bash
uv run spkezy model list                    # Supported models, even when offline
uv run spkezy model current                 # Running model and Nano style
uv run spkezy model use parakeet-ultra
uv run spkezy model use cohere-nano clean
uv run spkezy model use cohere-nano verbatim
uv run spkezy model use nemotron
uv run spkezy model use parakeet            # Back to Parakeet v3
```

Install the desired model first. Switch only while idle. Wait for the command
to print the new selection before recording. Loading one model releases the
previous one. If loading fails, spkezy tries to restore the previous model;
if that also fails, restart the daemon. A switch never writes your TOML.
Omit the Nano style to use the configured style. Restarting restores the
startup selection. The `dictation.model` setting takes precedence over the
legacy `dictation.backend` key.

### Parakeet Ultra and Cohere Nano (optional, CPU)

Install both Q8 models (~1.27 GB total) on NixOS:

```bash
data="${XDG_DATA_HOME:-$HOME/.local/share}/spkezy"
mkdir -p "$data"
nix-build contrib/dictation-models.nix -o "$data/models"
```

The Python dependency includes transcribe.cpp 0.6.0. On other Linux systems,
put the same two [pinned GGUF files](contrib/dictation-models.nix) in that
directory as `parakeet-ultra.gguf` and `cohere-nano.gguf`. The daemon does not
download these files. See the [CPU measurements](docs/cpu-dictation-research.md).

Set the startup model in `~/.config/spkezy/config.toml` and restart the daemon:

```toml
[dictation]
model = "parakeet-ultra"  # or "cohere-nano"

[dictation.parakeet-ultra]
vocabulary = ["PipeWire", "NixOS", "Straße von Hormus"]

[dictation.cohere-nano]
style = "clean"           # or "verbatim"
```

Both detect language automatically and transcribe on stop. Ultra uses phrases
as hints, not guaranteed spellings. Nano does not take hints. Its default
`clean` style removes fillers, repetitions and false starts without an LLM.
Use `verbatim` to retain them. For exact spelling corrections on any model,
use `[dictation.replacements]` as shown below.

### Streaming dictation on NixOS (optional, x86-64 CPU)

Choose Nemotron for less waiting after stop, not for higher accuracy.
Parakeet has lower published English and German word error rates.
See the [benchmarks and limitations](docs/asr-comparison.md).
This mode is for short dictation, not meetings or live captions.

Install the pinned NeMo-Speech.cpp runtime and Nemotron 3.5 Q8 model once per machine:

```bash
data="${XDG_DATA_HOME:-$HOME/.local/share}/spkezy"
mkdir -p "$data"
nix-build contrib/nemo-speech.nix -o "$data/nemotron"
```

Add these sections to `~/.config/spkezy/config.toml`:

```toml
[dictation]
model = "nemotron"

[dictation.boost]
PipeWire = 1.75
NixOS = 1.5
spkezy = 1.5

[dictation.replacements]
"pipe wire" = "PipeWire"
```

Both tables are optional. Boosts must be greater than 0 and at most 5. Start
low: higher weights can insert unrelated terms. An optional `phrases` list under
`[dictation]` uses boost 1 unless overridden. Replacements match whole words or phrases,
ignore case and run once after optional LLM cleanup, before output and stats.
Quote phrases with spaces or dots, e.g. `"Nix OS" = "NixOS"`.
Boosts apply only to Nemotron. Replacements apply to every model.

Restart the existing daemon. For the bundled systemd unit, run
`systemctl --user restart spkezy-daemon`. Use the actual unit name if you
manage it separately. Do not start a second daemon.

The daemon starts and stops its own loopback server. It streams PipeWire audio
during dictation, detects the language automatically and sends only the final
text to the usual output after stop. Phrase boosting needs no LLM. The Nix
package pins a tokenizer-equipped model because the v0.3.1 default download
ignores phrase boosts. Set `model = "parakeet"` and restart to restore the default.
If the runtime or weights are missing, startup fails instead of downloading a model.

### Auto-start on login (optional)

If you want the daemon always warm and ready, install the user service:

```bash
make install-service
systemctl --user start spkezy-daemon
```

Remove it with:

```bash
make uninstall-service
```

## Details

### Config File

Location: `$XDG_CONFIG_HOME/spkezy/config.toml` (or `~/.config/spkezy/config.toml`)

```toml
[audio]                         # See "Audio Input" section
input_device = "auto"          # "auto" | "default" | PipeWire source name

[dictation]
model = "parakeet"             # Default. The legacy backend key works if model is absent.

[output]                        # See "Output Behavior" section
post_clipboard_action = "none"  # "none" | "autotype" (see Output Behavior)
autotype_delay_ms = 0           # Keystroke delay in ms for autotype

[postprocess_llm]               # See "LLM Post-Processing" section
enabled = false
provider = "openai"
model = "gpt-4o-mini"
preferred_terms = ["foo", "bar"]
prompt_override = "Translate to German."
```

### Audio Input

`spkezy` captures audio via PipeWire (`pw-record`), which automatically uses the system default
audio source. When you change the default mic in your system settings (e.g. pavucontrol),
`spkezy` follows the change — no restart needed.

```toml
# $XDG_CONFIG_HOME/spkezy/config.toml
[audio]
input_device = "auto" # "auto" | "default" | PipeWire source name
```

You can inspect available sources with:

```bash
spkezy-daemon --list-devices
```

The output shows PipeWire audio sources and marks the current system default with `*`.

To use a specific source instead of the system default, set `input_device` to the full PipeWire
source name shown by `--list-devices` (e.g. `alsa_input.usb-FIFINE_Microphones-00.iec958-stereo`).

**Requires PipeWire.** The daemon checks for `pw-record` at startup and fails with a clear error
if it is not available.

### Output Behavior

`spkezy` always copies transcripts to the clipboard.
Optionally, it can autotype the transcript.

```toml
# $XDG_CONFIG_HOME/spkezy/config.toml
[output]
post_clipboard_action = "none" # "none" | "autotype"
autotype_delay_ms = 0          # Keystroke delay in ms for autotype
```

Notes: `autotype` is Wayland-only and requires `wtype`.
Set `autotype_delay_ms` to add a per-keystroke delay; `0` keeps current speed. Some applications can't handle a delay of 0.

### LLM Post-Processing of Transcripts

`spkezy` can optionally clean up transcripts using an LLM after transcription.
This is disabled by default.
When enabled, the daemon sends the raw transcript to OpenAI, applies a light cleanup, and returns the cleaned text for clipboard/auto-typing.
If the request fails or the API key is missing, `spkezy` falls back to the raw transcript.

```toml
# $XDG_CONFIG_HOME/spkezy/config.toml
[postprocess_llm]
enabled = true
provider = "openai"
model = "gpt-4o-mini"
# preferred_terms are soft-bias terms the model should prefer when ambiguous (not forced replacements)
preferred_terms = ["Parakeet", "custom glossary"]
# prompt_override is optional; omit it to use the default prompt
prompt_override = "Turn the following transcript into pirate-speak."
```

Note: Set your `OPENAI_API_KEY` API key in the environment to use this feature.

### Stats

Location: `$XDG_DATA_HOME/spkezy/stats/` (or `~/.local/share/spkezy/stats/`)

Daily JSONL files track each transcription: recording duration, transcription time, word count,
compute device, and audio input device.
The `spkezy stats` command displays a GitHub-style activity heatmap and summary table (today/week/month/all-time) with streak tracking.

```bash
spkezy stats          # Show heatmap and summary (last 3 months)
spkezy stats -n 6     # Show last 6 months
spkezy stats --json   # Export all stats as JSON
spkezy stats --clear  # Delete all stats and transcripts
```

### Transcripts

Location: `$XDG_DATA_HOME/spkezy/transcripts/` (or `~/.local/share/spkezy/transcripts/`)

By default, every transcription is automatically saved to daily JSONL files with timestamp and full text.

To keep stats without saving transcript text, disable transcript storage:

```toml
# $XDG_CONFIG_HOME/spkezy/config.toml
[stats]
store_transcripts = false
```

### Hyprland Integration

Add to your `~/.config/hypr/hyprland.conf`:

```bash
bind = $mainMod SHIFT CONTROL ALT, R, exec, uv run --project /path/to/spkezy spkezy toggle
```

Replace `/path/to/spkezy` with your installation directory.

## Development

Run `make chores` for lint, formatting, type checks and tests. Run `make test-all`
for the full suite. The Nemotron unit tests do not require downloaded models.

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

## Attribution

This project is a heavily modified fork of [edxeth/parakeet-dictation](https://github.com/edxeth/parakeet-dictation). Thanks to edxeth for the original work!
