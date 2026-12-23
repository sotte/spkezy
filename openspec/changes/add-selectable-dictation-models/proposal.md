# Selectable dictation models

## Why

Stefan can compare Parakeet Ultra and Cohere Nano in a terminal, but not with the normal dictation hotkey. Switching models should not require a separate recording tool or changes to the daemon loop.

## What Changes

- Keep Parakeet v3 as the default. Preserve existing Parakeet and Nemotron configuration.
- Add local Parakeet Ultra with phrase hints and Cohere Nano with clean or verbatim output. Both use the same CPU runtime.
- List models, inspect the current selection and change it while idle. Keep one model loaded. Do not edit the configuration file on a switch.
- Apply optional spelling replacements to all models after optional LLM cleanup.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `dictation`: Select a model and style, switch safely between recordings, and share final-text corrections across models.

## Impact

Move recognition code into `spkezy/backends/`. Update the daemon, CLI, Unix socket commands, configuration, model setup, tests and README. Use pinned transcribe.cpp bindings and local Q8 weights. Keep the existing capture, hotkeys, output, statistics and service entry points.
