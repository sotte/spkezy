# Desktop dictation check, 2026-12-23

NixOS, Ryzen 7 1700. Built `contrib/nemo-speech.nix`, including the pinned GGUF.
Started an isolated daemon with its own socket, config and data directory. Used
the real local model and WebSocket. A paced PCM subprocess replaced the microphone
and a test sink replaced clipboard output. No live systemd restart.

| Input | Stop command to transcript | Result |
| --- | ---: | --- |
| samples/sample1.wav | 638 ms | “This is a test one two three four Hello World” |
| samples/sample3.wav | 486 ms | German text included “Straße von Hormus” with Hormus in the phrase list. |

Both toggle-stop commands succeeded. Two separate outputs, one warm model.
Shutdown removed the socket and stopped the child. These are single runs, not
p95 or paste latency.

## Vocabulary check

Replayed sample1.wav with the same warm server. Boosts 2.5/1.5/2 for
Rematiq/NixOS/spkezy twice changed “This is a test” to “Zisse tests”.
At 1.75/1.5/1.5 the opening was correct. Verified the local correction
of “can you understand ramatic” to “can you understand Rematiq” on text.
Recognition of the spoken company name still needs a microphone test. Live hotkeys, clipboard and laptop performance remain unverified.
