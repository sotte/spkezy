# Dictation backend design

## Context

The daemon checks for Nemotron in the recording loop. It handles WAV files itself for Parakeet. The local comparison script has demonstrated that transcribe.cpp 0.6.0 can run both Ultra and Nano on the same 16 kHz mono input.

## Goals / Non-Goals

**Goals:** Keep the hotkey path independent of model choice. Keep weights warm between turns. Support temporary comparisons without editing a potentially read-only configuration.

**Non-goals:** No plugin system, simultaneous inference, automatic model downloads for Ultra or Nano, meeting support, or changes to the default model.

## Decisions

1. **One recording interface.** Put a small factory and two Python protocols in `spkezy/backends/`. A backend opens a session. The daemon passes signed PCM16 blocks to `send()` and calls `finish()` once on stop. Exiting without finishing discards the turn. This avoids separate batch and streaming code paths in the daemon.
2. **Share batch buffering, not decoding.** Parakeet v3 keeps its cached ONNX preference, NeMo fallback and temporary WAV cleanup. Nemotron owns the child process and opens a WebSocket per recording. Ultra and Nano share a transcribe.cpp adapter that converts PCM to float32 in memory. Load the native bindings only when needed. Use the released 0.6.0 package and explicitly installed Q8 files under the XDG data directory, not the ignored experiment directory.
3. **Separate recognition from corrections.** Parse model, style and vocabulary settings once. Keep Nemotron weights and Ultra hints model-specific. Move the existing one-pass spelling correction out of Nemotron. Do not hard-code personal vocabulary.
4. **Serialize switching with recording.** Reuse the Unix socket. Reserve the idle state atomically for either a recording or a switch. Have the daemon loop own loading and cleanup, not socket worker threads. Validate the target before unloading. Unload the previous model before opening another to avoid a two-model memory peak. On failure reload the previous selection; if recovery also fails, report both errors and stop rather than claim readiness.
5. **Use runtime overrides.** Accept `spkezy model use <model>` and an optional `clean` or `verbatim` argument only for Nano. Report the effective selection with `model current`. Do not rewrite TOML or persist an override elsewhere.

## Risks / Trade-offs

- Loading can take seconds. Reject conflicting commands while loading and return a clear result to the requesting client.
- Native wheels and weights can differ from the spike. Verify both models on the target NixOS machine with an isolated socket before recommending a switch.
- Shared replacements can alter legitimate words. Apply only explicit aliases and document that hints do not guarantee spelling.

## Migration Plan

Keep existing config files valid. Document model installation, startup selection and temporary switches. To roll back, select `parakeet` or restart with the previous configuration. Leave the running personal service and dotfiles unchanged during verification.
