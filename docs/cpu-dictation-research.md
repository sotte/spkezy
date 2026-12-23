# CPU-only English/German dictation

*23 December 2026. English and German dictation on a Ryzen 7 1700 running NixOS. The laptop has not been tested.*

**Keep Parakeet v3 as the default until a challenger wins on both machines.** See also [the earlier latency trial](asr-comparison.md).

## Ryzen 7 1700 results

**Try Parakeet Ultra first for accuracy at a modest delay.** Compared with FP32 v3 it made four fewer English errors and five fewer German errors. Its median delay increased by 0.53 s. For similar speed and less memory, try TranscribePsy2 INT8: it tied v3 on English, made one fewer German error and six fewer mixed errors. The timings are too close to call a speed improvement. For mostly mixed speech, Nano clean merits a separate trial. Cohere 2B had the fewest errors but took nearly four times as long as v3.

Lower is better in every column. Times are seconds after stop, not total compute time. A dash means not tested.

| Model | English WER | German WER | Mixed WER | Median s | p95 s | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Parakeet v3 FP32 ONNX | 7.53% | 4.44% | 6.61% | 1.79 | 2.94 | 3,258 |
| Parakeet v3 Q8 | 7.06% | 4.44% | — | 2.31 | 4.19 | 1,570 |
| QVAC TranscribePsy2 0.6B [INT8 ONNX][psy-onnx] | 7.53% | 4.22% | 5.41% | 1.72 | 3.00 | 1,909 |
| Parakeet Ultra Q8 | 6.59% | 3.33% | 6.41% | 2.32 | 4.23 | 1,339 |
| Cohere 2 Nano Q8 verbatim | 8.24% | 3.33% | — | 1.54 | 2.61 | 816 |
| Cohere 2 Nano Q8 clean | 8.00% | 3.33% | 2.61% | 1.58 | 2.55 | 816 |
| Cohere 2 2B Q8 clean | 6.12% | 2.67% | 2.40% | 7.12 | 12.87 | 2,556 |
| IBM Granite 5 TurboCTC multilingual Q8 | 8.47% | 4.00% | 5.01% | 2.17 | 3.74 | 747 |
| Nemotron Labs Unified Q8 offline | 8.00% | 4.22% | 9.62% | 2.35 | 4.11 | 1,324 |
| Nemotron 3.5 Q8 live | 11.76% | 9.56% | — | 0.46 | 0.65 | 952 |
| Canary Flash 180M Q8, known language | 16.94% | 5.56% | — | 0.94 | 1.50 | 979 |

**What changed on real examples:** On a mixed clip, v3 wrote “credit card belong time” for “credit card bill on time”. Nano clean got it right. Nano made 13 errors in 499 mixed reference words, compared with 33 for v3. In English alone it made 34 vs 32. Both missed “short clips” in the project's second recording. Granite emitted “Il Il.” on digital silence. These small samples do not establish which model needs fewer corrections in daily use.

## Local test method

- **English and German:** first 20 eligible recordings in each [FLEURS](https://huggingface.co/datasets/google/fleurs) test archive (`en_us`, `de_de`), 425 and 450 normalized reference words. Audio length: 4.32–43.38 s. These are read sentences, not short commands.
- **Mixed:** every 15th entry starting at index 0 from the [Perle German–English set](https://huggingface.co/datasets/Perle-ai/ASR_Code_Switch/tree/main/data/german_english). Score these 20 clips separately. They test switching within one recording.
- **Word error rate (WER):** sum of substitutions, insertions and deletions divided by reference word count. Use Whisper English normalization for English, then Unicode case folding and word extraction for all sets. Do not merge compounds. This ignores most formatting and treats `ß` like `ss`. One error changes the English score by 0.24 percentage points. Do not compare absolute scores across tables.
- **Delay:** warm model, one run per FLEURS clip, alternating languages. For batch models, time WAV load through final text. For live recognition, feed 16 kHz PCM at recording speed and subtract audio duration. Report median and nearest-rank p95 (38th of 40). Exclude model startup, microphone, clipboard, auto-type, boosts and LLM processing. A separate podcast job used CPU throughout the trial. Treat timings as approximate, not idle-machine results.
- **Peak memory:** Linux peak process RSS for the 40 clips plus three project samples and eight seconds of silence. Includes runtime and resident mapped weights, not just model files. For the live server, sum the Python client's and server's high-water marks, an upper bound. Mixed clips run separately.
- **Runtime:** spkezy FP32 ONNX with 16 logical CPUs, NeMo-Speech.cpp 0.3.1 with 560 ms steps, [transcribe.cpp 0.6.0](https://github.com/handy-computer/transcribe.cpp/tree/v0.6.0) Q8_0 and sherpa-onnx 2.0.4 INT8 with six threads each. All use CPU. Canary receives the correct language; all others run without a hint.

## What the public results support

[Open ASR Leaderboard v1.20.1][leaderboard]: English is the arithmetic mean of the same seven public short-form sets (excludes the two private scores); German is the leaderboard's FLEURS/Common Voice score. Lower word error rate (WER) is better. These are **not** tests of the CPU builds or necessarily auto language. The leaderboard removes punctuation and casing and allows equivalent compound splits; that is not the same as text ready to paste.

| Model and weight license | English WER | German WER | Practical CPU route |
| --- | ---: | ---: | --- |
| [Parakeet v3][v3], CC BY 4.0 | 6.51 | 4.12 | Existing FP32 ONNX control; [INT8 ONNX][v3-int8] or native Q8 for a smaller footprint. |
| [Cohere Transcribe 2][cohere], Apache-2.0 | 4.39 | 2.03 | [transcribe.cpp][cohere-native] Q8, 2.35 GB weights. Best scores in this shortlist. |
| [TheWhisper Large v3 Turbo][thewhisper], CC BY 4.0 | 4.96 | 3.02 | [CrispASR GGML][thewhisper-cpu], 870 MB Q8 or 470 MB Q4. Strong alternative; leaderboard uses XL GPU and known language, not these builds in auto. |
| [Cohere Transcribe 2 Nano][nano], Apache-2.0 | 5.22 | 3.42 | [transcribe.cpp][cohere-native] Q8, 528 MB weights. |
| [QVAC TranscribePsy2-0.6B][psy], Apache-2.0 release; CC BY 4.0 base | 5.29 | 3.70 | [Official GGUF][psy-gguf] in `qvac-fabric-speech.cpp`; also a [community sherpa-onnx export][psy-onnx]. |
| [OpenWhispr Ribbon 1][ribbon], AGPL-3.0 | 5.32 | 3.82 | Official sherpa-onnx hybrid INT8 (509 MB archive); verbatim and separate clean export. Strong English technical speech evidence (88.19% VoiceCodeBench entity match vs 78.81% for v3), but check copyleft obligations before distribution. |
| [Fluid Speech Pro][fluid], CC BY 4.0 | 5.43 | 3.76 | [Official ONNX][fluid-onnx] (801 MB INT8) for onnx-asr or sherpa-onnx, with optional clean mode. |
| [Parakeet Ultra][ultra], CC BY 4.0 | 6.05 | 3.78 | [transcribe.cpp GGUF][ultra-cpu] (740 MB Q8); no Photon or GPU needed. |
| [GigaAM Multilingual-v2][gigaam], MIT | 6.96 | 2.94 | [audio.cpp CPU][gigaam-cpu], Q8, auto, batch or true streaming. German-first option, not a clear English upgrade. |
| [QVAC TranscribePsy2-250M-EU-sub][psy250], Apache-2.0 release; CC BY 4.0 ancestry | 7.23 | 4.69 | [Official GGUF][psy250-gguf], 291 MiB Q8 or 211 MiB Q5. Eight languages including English/German; not baseline quality in either language here. |

## What to try, and what to watch

- **QVAC 0.6B:** This v3 fine-tune is batch-only and the official CPU GGUF transcribes without a language hint; it omits the NeMo clean adapter. Tether's greedy, verbatim comparison against its own NeMo weights shows just **+0.030/+0.010 percentage points** English/six-language WER at Q8 (715 MiB), and **+0.064/+0.027** at mixed Q5 (492 MiB). These are aggregate quantization deltas, not German-only or Ryzen latency/RSS. The local test used the community INT8 ONNX export, not QVAC's native GGUF. Use the documented [Linux CPU build][qvac-build] for the official weights. Preserve upstream attribution notices.
- **IBM Granite Speech 5.0 470M TurboCTC:** The [October multilingual checkpoint][granite] is Apache-2.0, punctuated, and needs no language hint. Use the [506 MB multilingual Q8 GGUF][granite-gguf] in transcribe.cpp, **not** the similarly named English-only registry artifact. The converter reports **5.30% vs 7.21% WER** for v3 F16 on its 17,858-clip English suite (Metal); Cohere's FLEURS comparison puts Granite at **4.60/4.98** EN/DE vs v3 **4.84/5.01**. Near parity on German read speech is not proof of quantized German dictation quality. Single-pass CTC and the smaller weights make this a useful latency/RAM experiment.
- **Fluid Speech Pro:** Automatic language recognition like v3 and a clean mode that drops repetitions and fillers. Its ONNX card reports **3.62% vs 3.53%** WER for greedy INT8 vs its own NeMo checkpoint on a small English subset. It uses weight-only `MatMulNBits`, not the same math as all models labelled INT8. This is the lowest-friction candidate if retaining Python/ONNX; keep clean-mode comparisons separate from verbatim accuracy.
- **Cohere Nano vs 2B:** Both are offline, have built-in clean/verbatim modes and support auto or explicit language; auto returns no language label. The [native port][cohere-native] reports Q8 peak RSS **0.65–0.97 GB vs 2.35–2.65 GB** across its CPU runs. On a Ryzen 7 PRO 4750U, warm compute for 11 s of speech was **528 ms vs 1.97 s** ([Nano][nano-cpu], [2B][2b-cpu]). For another AVX2 option, [cohear][cohear] reports **0.63 GB peak** at INT8 and 24.6× real time for Nano on a Ryzen 5 5600H; not a stop-to-paste number. [llama.cpp][nano-llama] also has a native server route if already deployed; pin a build with Cohere v2 support. Cohere reports a short-clip auto penalty under 3 s (+2.29 pp for Nano, +0.90 pp for 2B across Common Voice languages). On SwitchLingua, 2B scored 7.05% vs Nano 14.91% across language pairs; that is not a German–English-specific result.
- **[Nemotron Labs Unified](https://huggingface.co/nvidia/nemotron-labs-unified-asr-0.6b):** Different from Nemotron 3.5. NVIDIA reports 4.68% offline vs 4.93% for Parakeet on seven cleaned English sets. Buffered streaming recomputes context and raises WER to 5.41% at 1.12 s lookahead. Test offline first.
- **Ultra vs Redux:** Ultra is the straightforward Q8 swap **within transcribe.cpp**. The runtime reports 733 ms vs [v3's 729 ms][v3-cpu] for the same 11 s clip on the 4750U (different revisions); Photon GPU throughput gains do not imply a CPU speedup. [Redux][redux] is the smaller ternary sibling, not quantized Ultra. Its advertised 113× uses Zen 5 AVX-512 VNNI, unavailable on the AVX2 Ryzen 1700. [CrispASR's AVX2 build][crisp-install] can use the [217 MB Q2_0 repack][redux-cpu], but Moondream's German FLEURS score regressed from 4.13% to 5.42%, with a larger gap in noise. Skip if no quality regression is a hard requirement.

[Trelis Streaming Transcription 1][trelis] (Apache-2.0) is new, but scores 8.73/10.63 EN/DE and its [CPU llama.cpp GGUF route][trelis-cpu] is offline, not native streaming. For a live challenger to Nemotron, GigaAM has an actual CPU streaming route, though its offline leaderboard scores don't carry over. [Telegram TinyASR][tiny] (GPL-3.0-or-later) is an extreme memory fallback, not a quality upgrade (14.72/6.68 EN/DE).

## Decision gate

Use one warm, resident CPU model per run; pin graph/quant, runtime revision and thread count. Measure peak RSS and median/p95 **release-to-paste** on both machines with identical mic clips and no LLM cleanup. Count edits separately for English, German and mixed phrases, and include 1–3 s commands, names/identifiers, German compounds, punctuation and silence. Switching languages **between recordings** is not proof of **switching mid-sentence**. If Nano fails only on short auto clips, compare a deliberate language override before adding another model; [EN/DE-restricted language ID][lid] is possible but adds latency and does not solve within-clip mixing. On the Ryzen 1700, [ONNX Runtime documents AVX2 U8S8 saturation][ort]; if one INT8 export regresses, compare it with FP32 or a U8U8/weight-only export before blaming the model.

[leaderboard]: https://huggingface.co/spaces/hf-audio/open_asr_leaderboard?version=1.20.1
[v3]: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
[v3-int8]: https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx
[v3-cpu]: https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/parakeet-tdt-0.6b-v3.md#amd-ryzen-7-4750u-pro
[cohere]: https://huggingface.co/CohereLabs/cohere-transcribe-2.0
[nano]: https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano
[cohere-native]: https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/cohere-v2.md
[nano-cpu]: https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/cohere-transcribe-2.0-nano.md
[2b-cpu]: https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/cohere-transcribe-2.0.md
[cohear]: https://github.com/5z3f/cohear#benchmarks
[nano-llama]: https://huggingface.co/ggml-org/cohere-transcribe-2.0-nano-GGUF
[thewhisper]: https://huggingface.co/TheStageAI/thewhisper-large-v3-turbo
[thewhisper-cpu]: https://huggingface.co/cstr/thewhisper-large-v3-turbo-GGML
[psy]: https://huggingface.co/qvac/TranscribePsy2-0.6B
[psy-gguf]: https://huggingface.co/qvac/TranscribePsy2-0.6B-ggufs
[psy-onnx]: https://huggingface.co/mujoosmanovic/sherpa-onnx-transcribepsy2-0.6b-int8
[qvac-build]: https://github.com/tetherto/qvac-fabric-speech.cpp/blob/master/engines/parakeet/docs/build.md
[psy250]: https://huggingface.co/qvac/TranscribePsy2-250M-EU-sub
[psy250-gguf]: https://huggingface.co/qvac/TranscribePsy2-250M-EU-sub-ggufs
[ribbon]: https://huggingface.co/OpenWhispr/ribbon-1
[fluid]: https://huggingface.co/FluidVoice-Labs/fluid-speech-pro
[fluid-onnx]: https://huggingface.co/FluidVoice-Labs/fluid-speech-pro-onnx
[ultra]: https://huggingface.co/moondream/parakeet-ultra
[ultra-cpu]: https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/parakeet-ultra.md
[redux]: https://huggingface.co/moondream/parakeet-redux
[redux-cpu]: https://huggingface.co/cstr/parakeet-redux-GGUF
[crisp-install]: https://github.com/CrispStrobe/CrispASR/blob/main/docs/install.md
[granite]: https://huggingface.co/ibm-granite/granite-speech-5.0-470m-turboctc
[granite-gguf]: https://huggingface.co/vladers/granite-speech-5.0-470m-turboctc-GGUF
[gigaam]: https://huggingface.co/ai-sage/GigaAM-Multilingual-v2
[gigaam-cpu]: https://github.com/0xShug0/audio.cpp/blob/main/docs/models/gigaam_asr.md
[trelis]: https://huggingface.co/Trelis/streaming-transcription-1
[trelis-cpu]: https://huggingface.co/Trelis/streaming-transcription-1-GGUF#offline-llamacpp-vs-native-causal-streaming-behavior
[tiny]: https://huggingface.co/TelegramMessenger/TinyASR
[lid]: https://github.com/handy-computer/transcribe.cpp/blob/main/docs/langid.md
[ort]: https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html#when-and-why-do-i-need-to-try-u8u8
