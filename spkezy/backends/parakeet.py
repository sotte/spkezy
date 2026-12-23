"""Parakeet v3 using cached ONNX graphs or NeMo."""

import tempfile
import time
import warnings
import wave
from pathlib import Path
from typing import Any

from spkezy.audio import SAMPLE_RATE

MODEL_NAME = "nvidia/parakeet-tdt-0.6b-v3"
HF_MODEL_CACHE_DIR = Path.home() / ".cache/huggingface/hub/models--nvidia--parakeet-tdt-0.6b-v3"


def is_onnx_model_cached() -> bool:
    from spkezy.backends.onnx_inference import is_onnx_cached

    return is_onnx_cached()


def is_nemo_model_cached() -> bool:
    snapshots_dir = HF_MODEL_CACHE_DIR / "snapshots"
    return snapshots_dir.exists() and any(path.is_file() for path in snapshots_dir.rglob("*"))


def load_model(force_cpu: bool, log: Any) -> tuple[Any, str]:
    """Load ASR model - uses ONNX cache if available, falls back to NeMo."""
    # Suppress warnings
    warnings.filterwarnings("ignore")

    # Try ONNX path first (much faster: ~4s vs ~30s)
    if is_onnx_model_cached():
        from spkezy.backends.onnx_inference import load_onnx_model

        return load_onnx_model(log)

    # Fall back to NeMo
    log.info("model_loading_start", model=MODEL_NAME, backend="nemo")

    # Lazy imports - only load when actually starting daemon
    import nemo.collections.asr as nemo_asr
    import torch

    # Detect device
    use_cuda = torch.cuda.is_available() and not force_cpu
    device = "cuda" if use_cuda else "cpu"

    # Log device info
    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0)
        if use_cuda:
            cap = torch.cuda.get_device_capability()
            log.info(
                "device_detected",
                device="cuda",
                gpu=gpu_name,
                cuda_capability=f"{cap[0]}.{cap[1]}",
            )
        else:
            log.info(
                "device_detected",
                device="cpu",
                note="GPU available but using CPU (--cpu flag)",
                gpu=gpu_name,
            )
    else:
        log.info("device_detected", device="cpu", note="No CUDA GPU detected")

    # Load model
    t_start = time.perf_counter()
    model = nemo_asr.models.ASRModel.from_pretrained(MODEL_NAME)
    # Move to device
    model.to(device)
    model.eval()
    t_end = time.perf_counter()

    log.info("model_loaded", device=device, load_time_seconds=round(t_end - t_start, 1))

    return model, device


def loading_message(log: Any) -> str:
    if is_onnx_model_cached():
        loading_message = "Loading speech model..."
    elif is_nemo_model_cached():
        loading_message = "Loading speech model (NeMo backend)..."
    else:
        loading_message = (
            "First run: downloading ~2.5GB speech model. "
            "Daemon will be ready when download finishes."
        )
        log.info(
            "model_download_required",
            model=MODEL_NAME,
            cache_dir=str(HF_MODEL_CACHE_DIR),
            size="~2.5GB",
        )

    return loading_message


def transcribe(model: Any, pcm: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        with wave.open(tmp.name, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)  # 16-bit PCM
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(pcm)
        result = model.transcribe([tmp.name], verbose=False)
    if isinstance(result, list):
        if not result:
            return ""
        result = result[0]
    return str(getattr(result, "text", result))
