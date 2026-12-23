## 1. Dictation
- [x] 1.1 Document NixOS CPU setup, pinned runtime, tokenizer-equipped model and opt-in configuration.
- [x] 1.2 Stream existing PCM to a warm loopback recognizer. Collect final events in order, flush on stop and reset between recordings.
- [x] 1.3 Pass per-phrase boosts (default 1) and correct known aliases locally. Start with automatic language selection and right context 6.
- [x] 1.4 Preserve output and statistics. Test partials, multiple finals, cancellation, timeouts, missing model and disconnects.
- [x] 1.5 Run make chores.

## Follow-up before changing defaults

Desktop and laptop correction counts and p95 stop-to-paste comparisons remain unmeasured. Track these in `docs/asr-comparison.md`. This release keeps Nemotron opt-in.
