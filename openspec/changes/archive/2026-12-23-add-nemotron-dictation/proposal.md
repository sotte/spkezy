# Add optional Nemotron dictation

## Why
Streaming during dictation reduced the wait after stop on three desktop clips. The current model remains the fallback choice until laptop latency and bilingual accuracy are known.

## What Changes
- Add an opt-in Nemotron 3.5 Q8 backend for short dictation. Keep Parakeet as default.
- Use the existing PipeWire capture and a warm, local NeMo-Speech.cpp server. Use its WebSocket protocol and built-in phrase boosting, not a custom decoder or an LLM. Allow per-phrase weights and local spelling replacements.
- Keep existing hotkeys and output. No meeting mode, speaker models or live text UI.

## Impact
Daemon, configuration, local model setup and tests. The experimental backend requires a local runtime and a tokenizer-equipped GGUF.
