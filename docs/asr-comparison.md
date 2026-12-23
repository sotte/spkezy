# Local speech recognition for spkezy

**Keep Parakeet as the default.** Nemotron reduces the delay after stop, but its shorter context can cost accuracy. [Installation and configuration](../README.md#streaming-dictation-on-nixos-optional-x86-64-cpu). Meetings remain research only.

### English and German accuracy

NVIDIA reports these FLEURS word error rates. Lower is better. These come from separate model cards, not the local quantized builds. Normalization can differ.

| Model | English | German |
| --- | ---: | ---: |
| [Parakeet TDT v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | 4.85% | 5.04% |
| [Nemotron 3.5 Streaming](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b), automatic language, 560 ms | 8.80% | 8.58% |

## Desktop CPU trial, 23 December 2026

NeMo-Speech.cpp v0.3.1 ran on NixOS, Ryzen 7 1700, without compilation. See the [packaged runtime](../contrib/nemo-speech.nix). The Linux x86-64 CPU archive includes its libraries. Only the executable's ELF interpreter needed patching. Both model downloads passed SHA-256 verification. The measurements below predate daemon integration.

Milliseconds from submission of a complete WAV to text, or last PCM block to final text for live recognition. No clipboard or post-processing. Batch columns: median of five warm runs per clip. Existing ONNX runs in process, native batch over loopback HTTP. Live: one real-time WebSocket replay per clip in 2,048-byte blocks, not a p95 estimate.

| Sample | Parakeet FP32 ONNX | Parakeet Q8 batch | Nemotron Q8 batch | Nemotron Q8 live, tuned |
| --- | ---: | ---: | ---: | ---: |
| English 5.7 s | 720 | 892 | 1,151 | 420 |
| English 14.4 s | 1,757 | 1,856 | 2,643 | 415 |
| German 10.0 s | 1,185 | 1,472 | 2,022 | 639 |
| Peak process RSS, MiB | 2,900 | 779 | 1,167 | Not measured |

Parakeet Q8 matched all three ONNX texts exactly. Nemotron batch was slower. Streaming reduces the wait by processing audio during speech. Default streaming misheard “This is a test” as “Dissässe tests”. `--asr.streaming.rnnt_right_context 6` (560 ms steps) fixed this clip in auto mode. Punctuation and capitalization still need evaluation.

**Vocabulary trap:** the v0.3.1 alias `nemotron-3.5` pins `1c8deaecc64b` without the tokenizer. The server accepted the phrase list but logged `boosting disabled`. Pass the [corrected GGUF](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b/blob/ea30d66debe3740a08b573244286791d423d6b3e/nemotron-3.5-asr-streaming-0.6b.q8_0.gguf) by path. With `Hormus`, `Raketenangriff` and `dictation`, boost 1 fixed “Homus” to “Hormus”. Boost 2 or 3 inserted “Raketenangriff” into unrelated English speech. Start at 1, test negatives. Do not switch defaults yet.

**Before considering a default change:** compare correction counts and p95 stop-to-paste latency on both the desktop and laptop with the same recordings. This comparison is pending.

## English/German dictation

*Checked 23 December 2026. Scope: downloadable weights for local, stop-to-transcribe dictation; not cloud APIs or live partials.*

**Keep Parakeet v3 as the default until both machines pass.** The table ranks accuracy, not desktop suitability. See the [local CPU comparison](cpu-dictation-research.md) for English, German and mixed speech, latency and RAM.

### Comparable word error rates

All values are WER percentages (lower is better) from the [Hugging Face Open ASR Leaderboard][leaderboard], v1.20.1 (22 December 2026). English is the arithmetic mean of the same seven public short-form sets, excluding the two private sets. German is the leaderboard's German score (FLEURS and Common Voice). Model cards are linked for weights, licenses and runtimes.

| Local model | English WER | German WER | Dictation relevance |
| --- | ---: | ---: | --- |
| [NVIDIA Parakeet TDT 0.6B v3][parakeet] | 6.51 | 4.12 | Current baseline; leaderboard's regular row. Its `fast-gpu-asr` row is 6.38 / 4.02. |
| [Cohere Transcribe 2][cohere] | **4.39** | **2.03** | 2B, Apache-2.0; local Transformers, verbatim or clean output. |
| [TheWhisper Large V3 Turbo][thewhisper] | 4.96 | 3.02 | CC BY 4.0 fine-tune; leaderboard result is the XL build, not stock Whisper Turbo. Check the documented TensorRT/runtime requirements. |
| [Cohere Transcribe 2 Nano][nano] | 5.22 | 3.42 | 450M, Apache-2.0; same local runtime and output modes as the 2B model. |
| [QVAC TranscribePsy2-0.6B][psy] | 5.29 | 3.70 | Apache-2.0 Parakeet v3 fine-tune; NeMo score here, not a result for the CPU GGUF. |
| [Qwen3-ASR-1.7B][qwen] | 5.75 | 3.88 | Apache-2.0 bilingual alternative; leaderboard uses the Transformers-native `-hf` checkpoints. The 0.6B variant scores 6.60 / 6.65. |
| [Moondream Parakeet Ultra][ultra] | 6.05 | 3.78 | CC BY 4.0, same architecture and size as v3; published local runtime is Photon on GPU. |
| [QVAC TranscribePsy2-250M-EU-sub][psy250] | 7.23 | 4.69 | Apache-2.0 small European-language model including English and German; CPU GGUF also available. |
| [OpenAI Whisper Large v3][whisper] | 7.84 | 4.00 | Useful established comparator; weaker on English here, roughly level with v3 on German. |

**New releases worth putting in context:** [AISpeech ASR 1206][aispeech] scores **4.74% English** on the same seven sets, but its card only validates English. AISpeech's [1212 Pro][aispeech-pro] scores **4.07% English** but uses a 20.39B-parameter ensemble (59 GiB peak VRAM in the reported run). [Odesa-1 Pro][odesa] scores **4.40% English / 2.28% German**, but is a noncommercial ensemble. Newer does not necessarily mean better for a bilingual desktop daemon: [dots.scribe-mini][dots] is an English/Mandarin meeting model, not an English/German dictation comparison.

**Cross-check and limits:** In Cohere's separately scored, same-run FLEURS test, English/German WER was **4.84 / 5.01** for Parakeet v3, **3.95 / 3.68** for Nano, and **2.98 / 2.45** for Transcribe 2 ([per-language table][cohere]). These results corroborate the direction, but are not interchangeable with the leaderboard's German aggregate or with other model-card runs. The benchmarks are not personal dictation and normalized WER does not measure punctuation, casing or editing effort. These published scores do not measure our CPU builds. GPU batch throughput does not predict CPU latency after releasing the hotkey. Compare the exact intended runtime and quantization on the same English/German mic clips, with post-processing off; check names, compounds, punctuation, mixed-language phrases, silence hallucinations, stop-to-text latency and peak memory.

[leaderboard]: https://huggingface.co/spaces/hf-audio/open_asr_leaderboard?version=1.20.1
[parakeet]: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
[cohere]: https://huggingface.co/CohereLabs/cohere-transcribe-2.0
[nano]: https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano
[thewhisper]: https://huggingface.co/TheStageAI/thewhisper-large-v3-turbo
[psy]: https://huggingface.co/qvac/TranscribePsy2-0.6B
[psy250]: https://huggingface.co/qvac/TranscribePsy2-250M-EU-sub
[qwen]: https://huggingface.co/Qwen/Qwen3-ASR-1.7B
[ultra]: https://huggingface.co/moondream/parakeet-ultra
[whisper]: https://huggingface.co/openai/whisper-large-v3
[aispeech]: https://huggingface.co/AISpeech/aispeech-ASR-1206-hf
[aispeech-pro]: https://huggingface.co/AISpeech/aispeech-ASR-pro-1212-hf
[odesa]: https://huggingface.co/SperoAI/odesa-1-pro
[dots]: https://huggingface.co/dots-studio/dots.scribe-mini

## Replace the export and decoder

[`export_onnx.py`](../spkezy/export_onnx.py) exports and consolidates weights. It does not quantize them. Both cached ONNX graphs inspected here contain only FP32 initializers, about 2.4 GiB combined. [`onnx_inference.py`](../spkezy/backends/onnx_inference.py) implements feature extraction and greedy TDT decoding. None of the following options needs that code. Use the files built for the chosen runtime. GGUF and ONNX files are not interchangeable across all engines.

| Runtime | What to try | Trade-off |
| --- | --- | --- |
| [onnx-asr](https://github.com/istupakov/onnx-asr/blob/main/docs/usage.md) | Load [Parakeet v3 INT8](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/tree/main) once, call `recognize` per clip. | Smallest Python change. Voice activity detection (VAD) can split at pauses, but does not make v3 a streaming model. |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/blob/master/python-api-examples/offline-nemo-parakeet-decode-file.py) | [Prebuilt INT8 transducer](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8) on CPU. | Also offers [offline diarization](https://github.com/k2-fsa/sherpa-onnx/blob/master/python-api-examples/offline-speaker-diarization.py) with separate segmentation and embedding models. |
| [transcribe.cpp](https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/cohere-v2.md) | Compare Parakeet and both Cohere models in one native engine. | Newer than our [previous checkout](transcribe-cpp-evaluation.md). Pin a revision. The [Python binding](https://github.com/handy-computer/transcribe.cpp/tree/main/bindings/python) still requires a local shared library. |
| [NeMo-Speech.cpp v0.3.1](https://github.com/NVIDIA/NeMo-Speech.cpp/releases/tag/v0.3.1) | Linux CPU binaries, prebuilt NVIDIA weights, offline Parakeet and live Nemotron. | Best way to try both workflows in one runtime if we keep Parakeet. A local server adds a process to manage. |

**CPU cost matters more than parameter count.** On the same Ryzen 7 PRO 4750U, transcribe.cpp reports 528 ms for [Nano](https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/cohere-transcribe-2.0-nano.md) versus 1.97 s for [2B](https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/cohere-transcribe-2.0.md) on an 11 s clip. Q8_0 downloads are 528 MB and 2.35 GB. These are warm compute times, not end-to-end spkezy measurements. Both support clean and verbatim text. Neither has native streaming or speaker labels.

## Recordings and meetings

[`record_audio`](../spkezy/daemon.py) has no two-minute timer. It collects 2,048-byte blocks until stop, shutdown or end of input. One hour of 16 kHz mono PCM16 is 115.2 MB before the join, WAV and inference buffers. Only the Parakeet backend buffers the entire recording. Nemotron forwards PCM blocks as they arrive. [NVIDIA](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) reports 24 minutes with full attention on an 80 GB A100 or three hours with local attention. Neither figure guarantees that our ONNX export can do the same. [Buffered v3 inference](streaming-research.md) repeats work on overlapping windows. Native streaming retains encoder state.

**Diarization** labels who spoke when. Speaker-attributed ASR attaches words to those labels. Neither produces isolated voice recordings. On calls, capture the microphone and the PipeWire playback monitor separately if possible. That keeps local and remote speech distinct even during overlap. The current [capture path](../spkezy/capture.py) selects one source, which can miss the remote side entirely.

| Need | Candidate | Important limit |
| --- | --- | --- |
| Live English and German | [Nemotron 3.5 ASR Streaming 0.6B](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b) plus [Nemotron 3 Diarization](https://huggingface.co/nvidia/Nemotron-3-Diarization), both OpenMDW-1.1 | Up to eight speaker slots. ASR chunks of 80–1,120 ms are not the time to stable speaker labels. Word tagging cannot recover words lost in overlap. |
| Frequent interruptions in English | [Multitalker Parakeet](https://huggingface.co/nvidia/multitalker-parakeet-streaming-0.6b-v1) with a diarizer | [NeMo Speech](https://huggingface.co/nvidia/Nemotron-3-Diarization/blob/main/ASR_INTEGRATION_GUIDE.md) runs separate ASR state per speaker. This costs more than tagging one transcript. The [transcribe.cpp bundle](https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/multitalker-parakeet-streaming-0.6b-v1.md) exposes speaker text through its offline API only. |
| One model with live speaker labels | [VibeVoice-ASR-Streaming](https://huggingface.co/microsoft/VibeVoice-ASR-Streaming-7B), 1.5B or 7B, MIT | [Released checkpoints](https://arxiv.org/html/2609.02812v1) cover eight minutes. About two seconds of algorithmic latency before compute. Restarting requires speaker matching across windows. |
| One model after the meeting | [MOSS-Transcribe-Diarize](https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize), 0.9B, Apache-2.0 | Current upstream card claims 50+ languages and up to 90 minutes per pass with timestamps and anonymous speakers. Check the exact conversion and output token budget before relying on long sessions. |
| High-end offline comparison | [Nemotron 3.5 Transcribe 30B-A4B](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B), OpenMDW-1.1 | Built-in speaker attribution. NVIDIA reports 10.98% long-form WER versus 13.37% for v3, and 15.80% speaker-attributed cpWER across four meeting/call sets. Different tests from the dictation table. Not the 0.6B streaming model. |

## Follow-up experiments

1. **NixOS.** Repeat the [desktop setup](../contrib/nemo-speech.nix) on the laptop. Verify offline startup after caching.
2. **Model selection.** The [CLI](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/v0.3.1/docs/cli.md) selects supported models with `--model`. The [server](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/v0.3.1/docs/api.md) accepts the loaded ASR model's ID, not arbitrary hot swaps. Restart with another checkpoint for comparisons. Test Parakeet v3 Q8 first to isolate the runtime change, then Nemotron 3.5 Q8 for both modes.
3. **Short dictation.** Compare against today's warm FP32 ONNX daemon on identical English, German and mixed clips. Keep clipboard and auto-type. Measure median and p95 stop-to-paste, corrections per clip and peak RSS on each machine. Proposed gate: p95 no more than 20% slower on either machine, no more corrections in either language. Test streaming during speech with output only on stop.
4. **Custom vocabulary.** Use one local phrase list, no LLM or extra service. Pass it via [word boosting](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/v0.3.1/docs/asr/configuration.md#word-boosting) using `--speech-context` or `speech_contexts`. Cache-aware RNNT supports it. Parakeet TDT ignores it. Verify Nemotron 3.5 with boosting off and on, starting at 1. Count exact spellings of spkezy, NixOS, REMATIQ and German compounds, plus false insertions on unrelated speech.
5. **Meetings.** Past memory failures motivated the short recording limit. Never accumulate a meeting in RAM. Write recoverable audio chunks to disk independently of a bounded recognition queue. Replay an hour of permitted YouTube podcast audio at real speed, with English and German speakers or separate episodes. Feed 16 kHz PCM16 to the [local WebSocket](https://github.com/NVIDIA/NeMo-Speech.cpp/blob/v0.3.1/docs/api.md#websocket-v1audiotranscriptionsrealtime) with Nemotron 3 Diarization, speaker labels and word timestamps enabled. Check combined RSS over time, queue lag, dropped audio and final words. Require sustained real-time operation and a memory plateau on both machines.
6. **Score who said what.** Save completed turns as `Speaker A: text`, not a timeline. Map labels to names once per recording. Automatic recognition of known people is a separate capability. Manually label excerpts near the start, middle and end, including overlap and returning speakers. Count wrong-speaker words and identity swaps using one mapping for the whole session. Check reconnects. Podcast captions alone are not speaker ground truth.
