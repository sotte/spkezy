# Local verification: selectable models

On 23 December 2026, an isolated NixOS daemon processed ten turns on CPU. The normal client sent model commands over a temporary Unix socket. A subprocess replayed the PCM from `samples/sample1.wav` and `samples/sample3.wav` in place of the microphone. Nemotron received paced audio. Notifications, sound, clipboard and stats writes were disabled or intercepted. The test did not use the running service.

Each selection returned its name and style via `model current`. Each turn went from idle to recording to transcribing to idle. The daemon rejected a model switch during each recording. Each turn delivered one transcript and one stats call.

| Selection | English excerpt | German excerpt |
| --- | --- | --- |
| Parakeet v3 ONNX | This is a test 1, 2, 3, 4. | Straße von Hamuz |
| Parakeet Ultra, hint “Straße von Hormus” | This is a test 1, 2, 3, 4. | Straße von Hormus |
| Cohere Nano clean | This is a test: one, two, three, four. | Straße von Hormuz |
| Cohere Nano verbatim | This is a test: one, two, three, four. | Straße von Hormuz |
| Nemotron streaming | This is a test one two three four | Straße von Homus |

Both Nano styles produced the same words on these samples. The adapter tests verify the distinct style arguments. This is a switching check, not an accuracy benchmark.

Removing the isolated link to the Q8 files made a switch to Nano fail without displacing Ultra. Restoring the link allowed the next switch. Switching from Nemotron back to v3 and shutting down left no child process or socket. The test config was byte-for-byte unchanged.

## Checks

- After review, repeated all ten isolated dictations with atomic toggles and bounded waits for microphone data. All passed, including shutdown and cleanup.
- `make chores`: lint, format, type checks and the testmon selection passed.
- `make test-all`: 157 passed, two existing SWIG deprecation warnings.
- `git diff --check`: passed.
- `bunx @fission-ai/openspec@latest validate --all --strict`: the change and all seven specs passed.
