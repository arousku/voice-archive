"""s2b spike: run faster-whisper once on CUDA float16 and once on CPU int8.

Synthetic input only. Never run this on a real recording.

    espeak-ng -v fi -w /tmp/fi.wav "Hei, tämä on synteettinen testilause."
    .venv/bin/python scripts/asr_spike.py ~/.local/state/voice-archive/models/large-v3-turbo /tmp/fi.wav
"""
import ctypes
import glob
import importlib.util
import os
import sys
import time


def preload_cuda_wheels() -> None:
    """pip puts cuBLAS and cuDNN in site-packages, not on the loader path."""
    for pkg, patterns in (("nvidia.cublas", ["libcublasLt.so.12", "libcublas.so.12"]),
                          ("nvidia.cudnn", ["libcudnn*.so.9"])):
        spec = importlib.util.find_spec(pkg)
        if spec is None:
            continue
        lib = os.path.join(list(spec.submodule_search_locations)[0], "lib")
        for pattern in patterns:
            for path in sorted(glob.glob(os.path.join(lib, pattern))):
                ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)


def main() -> None:
    model_dir, wav = sys.argv[1], sys.argv[2]
    preload_cuda_wheels()
    from faster_whisper import WhisperModel

    for device, compute_type in (("cuda", "float16"), ("cpu", "int8")):
        t0 = time.monotonic()
        try:
            model = WhisperModel(model_dir, device=device, compute_type=compute_type,
                                 local_files_only=True)
            t1 = time.monotonic()
            segments, info = model.transcribe(wav, language="fi", beam_size=5, vad_filter=True)
            text = " ".join(s.text.strip() for s in segments)
            t2 = time.monotonic()
            print(f"{device}/{compute_type}: load {t1 - t0:.1f}s, "
                  f"transcribe {t2 - t1:.1f}s, audio {info.duration:.1f}s")
            print("  text:", text)
        except Exception as e:  # spike: report and try the next device
            print(f"{device}/{compute_type}: FAILED {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
