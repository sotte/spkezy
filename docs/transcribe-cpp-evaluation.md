# transcribe.cpp evaluation for spkezy

Checked against the local checkout at `~/coding/transcribe.cpp` (HEAD
`5a5a496`, version `0.1.3`) and the current spkezy architecture.

## Verdict

`transcribe.cpp` looks promising, but it is not a drop-in replacement. It is a
native ggml/GGUF inference library with a real streaming C API, official
(in-development) Python bindings, CPU/Metal/Vulkan/CUDA backends, quantized
models, and broad model-family coverage.

The important distinction is model-specific: spkezy's current
`parakeet-tdt-0.6b-v3` is supported by transcribe.cpp, but its model card
explicitly describes it as **offline-only**. Real-time transcription requires
a different checkpoint.

## Streaming model candidates

| Model | Streaming behavior | Quality / size | Assessment |
| --- | --- | --- | --- |
| `parakeet-unified-en-0.6b` | Buffered streaming; 80 ms to 2.08 s lookahead configurations | 1.59% offline WER; Q8_0 731 MB | Best English accuracy candidate. Practical 160–480 ms configurations are available; 80 ms has a large WER regression. |
| `nemotron-speech-streaming-en-0.6b` | Cache-aware streaming; 0/80/480/1040 ms lookahead | 2.31% streaming WER; Q8_0 696 MB | Simple, purpose-built English streaming model with excellent CPU/Vulkan speed. |
| `nemotron-3.5-asr-streaming-0.6b` | Cache-aware streaming; 0/240/480/1040 ms lookahead | 32 locales; Q8_0 716 MB; 3.06% LibriSpeech WER | Best fit if multilingual streaming matters, with an accuracy trade-off vs current v3. |
| Moonshine Streaming small/medium | True incremental streaming; roughly 240 ms encoder right-context | 2.54% / 2.16% WER; Q8_0 189 / 282 MB | Excellent low-memory English options; no timestamps and lower accuracy than Parakeet Unified. |
| `voxtral-mini-4b-realtime-2602` | Streaming audio-LLM; configurable 80 ms–2.4 s delay | 2.07% WER; Q8_0 4.73 GB | Technically interesting, but too large and too slow for a sensible first spkezy backend. |

The benchmark tables in the model docs report the 0.6B streaming models at
roughly 7–9x realtime on the documented Ryzen CPU and 12–14x on Vulkan. These
are upstream measurements, not a guarantee for this host.

Primary sources: `README.md`, `docs/models/parakeet-tdt-0.6b-v3.md`,
`docs/models/parakeet-unified-en-0.6b.md`,
`docs/models/nemotron-speech-streaming-en-0.6b.md`,
`docs/models/nemotron-3.5-asr-streaming-0.6b.md`,
`docs/models/moonshine-streaming.md`, and `docs/models/voxtral-realtime.md`.

## What spkezy would gain

- **Model choice:** multiple ASR families, English-specialized and
  multilingual models, plus different latency/quality/memory points.
- **Actual incremental inference:** `transcribe_stream_begin/feed/finalize`
  maintains committed and tentative text, so the library handles partial
  hypotheses and revisions instead of spkezy repeatedly running batch ASR.
- **Smaller deployment options:** current Parakeet v3 has published GGUFs from
  740 MB (Q8_0) down to 502 MB (Q4_K_M), versus spkezy's roughly 2.5 GB NeMo
  model cache. Moonshine can be much smaller.
- **Less ML-runtime weight:** a native backend could remove NeMo, PyTorch,
  ONNX Runtime, SentencePiece decoding, and spkezy's manual ONNX preprocessing.
  PipeWire, NumPy for PCM conversion, daemon IPC, output, stats, and optional
  LLM post-processing would remain. This is an architectural inference, not a
  measured packaging result.
- **Portable acceleration:** CPU fallback plus Vulkan/CUDA/Metal paths instead
  of the current ONNX path's CPU-only execution provider.
- **A stable model capability surface:** the API exposes language,
  timestamp, streaming, and backend capabilities before running a model.

## Costs and risks

- The Python binding is explicitly in development and local shared-library
  loading is required; published wheels are not established in this checkout.
- The native library is pre-1.0. Its ABI may change between minor releases;
  spkezy should pin an exact revision and binding/native version.
- GGUF model acquisition, cache management, and model-specific licenses become
  spkezy responsibilities.
- Current capture buffers s16 PCM, writes a WAV, and transcribes only after
  stop. Streaming requires converting chunks to float32 and feeding a live
  session while capture continues.
- The current clipboard/autotype path is final-result oriented. Tentative text
  can be revised; type-along output should use only committed text, and even
  that needs UX testing. LLM post-processing should remain final-only.
- Reported WER is not a substitute for testing personal dictation data.

## Recommended path

1. Build the native library and Python binding locally; pin the exact
   transcribe.cpp revision.
2. Add an **optional offline backend** using current
   `parakeet-tdt-0.6b-v3-Q8_0.gguf`. Compare output and latency with the current
   ONNX path on spkezy samples and personal recordings.
3. If the result is good, add a separate streaming mode. Use
   `parakeet-unified-en-0.6b` for English accuracy or Nemotron 3.5 for
   multilingual streaming. Keep existing final clipboard/autotype behavior
   until committed/tentative output is proven.

The project is interesting enough to prototype. I would not replace the
current path wholesale before the optional offline adapter and a host-specific
streaming benchmark pass.
