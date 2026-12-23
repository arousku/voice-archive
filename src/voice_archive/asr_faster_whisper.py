"""faster-whisper backend and `asr.toml` (ADR 0004, M2 slice s2f).

The `[asr]` extra is imported only when a backend loads, so the core install
stays dependency-free. Code never downloads a model: it passes a local folder
and `local_files_only=True`, and sets HF_HUB_OFFLINE=1 before the import.
"""

from __future__ import annotations

import ctypes
import glob
import importlib.util
import math
import os
import sys
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from . import asr, backup_log, store
from . import name_list as names
from .archive import ArchiveError

CONFIG_NAME = "asr.toml"
DEVICES = ("auto", "cuda", "cpu")
DEFAULT_COMPUTE = {"cuda": "float16", "cpu": "int8"}
HUB_REPOS = {"large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
             "large-v3": "Systran/faster-whisper-large-v3"}  # from faster_whisper/utils.py 1.2.1


# faster-whisper 1.2.1 asks the Hub for a tokenizer when tokenizer.json is missing, and local_files_only does not
# stop that call. A cached "openai/whisper-tiny" tokenizer would also load without a message (F3).
MODEL_FILES = ("model.bin", "tokenizer.json", "preprocessor_config.json")


def missing_model_files(path: Path) -> list[str]:
    return [name for name in MODEL_FILES if not (path / name).is_file()]


def download_hint(model: str, path: Path) -> str:
    repo = HUB_REPOS.get(model, "<huggingface repo of a CTranslate2 model>")
    return f"hf download {repo} --local-dir {path}"


@dataclass(frozen=True)
class AsrConfig:
    model: str = "large-v3-turbo"
    model_dir: Path | None = None  # None: <State root>/models
    device: str = "auto"
    compute_type: str = "auto"  # auto: float16 on CUDA, int8 on CPU
    language: str = "fi"  # "auto": Whisper detects it from the first 30 s of the clip
    multilingual: bool = False  # True: detect the language again for every 30 s window (mixed-language clips)
    languages: tuple[str, ...] = ()  # detection may only choose among these (empty: any language)
    beam_size: int = 5
    vad_filter: bool = True
    condition_on_previous_text: bool = True  # False: less prone to repetition loops, text less consistent across windows
    name_list: bool = False  # True: <Archive root>/name-list.txt goes to the engine as hotwords (off until measured)

    def model_path(self) -> Path:
        base = self.model_dir if self.model_dir is not None else backup_log.state_root() / "models"
        return base / self.model


_TYPES = {"model": str, "model_dir": str, "device": str, "compute_type": str, "language": str,
          "multilingual": bool, "languages": list, "beam_size": int, "vad_filter": bool,
          "condition_on_previous_text": bool, "name_list": bool}


def _checked(values: dict, source: str) -> dict:
    """Unknown keys and wrong types are errors: a typo must not fall back to a default silently."""
    out = {}
    for key, value in values.items():
        if value is None:
            continue
        if key not in _TYPES:
            raise ArchiveError(f"{source}: unknown key {key!r} (known: {', '.join(_TYPES)})")
        kind = _TYPES[key]
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            raise ArchiveError(f"{source}: {key} must be {kind.__name__}")
        if key == "languages":
            if not value or not all(isinstance(v, str) and v.isalpha() and v.islower() for v in value):
                raise ArchiveError(f"{source}: languages must be a non-empty list of codes such as [\"fi\", \"cs\"]")
            value = tuple(value)
        out[key] = value
    if "model" in out and (not out["model"] or "/" in out["model"] or out["model"] in (".", "..")):
        raise ArchiveError(f"{source}: model must be a folder name under model_dir, not a path")
    if "model_dir" in out:
        path = Path(out["model_dir"]).expanduser()
        if not path.is_absolute():
            raise ArchiveError(f"{source}: model_dir must be an absolute path")
        out["model_dir"] = path
    if "device" in out and out["device"] not in DEVICES:
        raise ArchiveError(f"{source}: device must be one of {', '.join(DEVICES)}")
    if "beam_size" in out and out["beam_size"] < 1:
        raise ArchiveError(f"{source}: beam_size must be 1 or more")
    for key in ("compute_type", "language"):
        if key in out and not out[key]:
            raise ArchiveError(f"{source}: {key} must not be empty")
    return out


def load_config(overrides: dict | None = None, path: Path | None = None) -> AsrConfig:
    """Defaults, then `<State root>/asr.toml` (if it exists), then command flags."""
    path = path if path is not None else backup_log.state_root() / CONFIG_NAME
    config = AsrConfig()
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raw = None
    except OSError as exc:
        raise ArchiveError(f"cannot read {path}: {exc}") from None
    if raw is not None:
        try:
            data = tomllib.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
            raise ArchiveError(f"{path}: not valid TOML: {exc}") from None
        config = replace(config, **_checked(data, str(path)))
    return replace(config, **_checked(overrides or {}, "command line"))


def preload_cuda_wheels() -> None:
    """pip puts cuBLAS and cuDNN in site-packages, not on the loader path (WSL gives only libcuda)."""
    for pkg, patterns in (("nvidia.cublas", ["libcublasLt.so.12", "libcublas.so.12"]),
                          ("nvidia.cudnn", ["libcudnn*.so.9"])):
        try:
            spec = importlib.util.find_spec(pkg)
        except ModuleNotFoundError:
            spec = None
        if spec is None or not spec.submodule_search_locations:
            continue
        lib = os.path.join(list(spec.submodule_search_locations)[0], "lib")
        for pattern in patterns:
            for path in sorted(glob.glob(os.path.join(lib, pattern))):
                try:
                    ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass  # the CUDA warm-up then fails and auto falls back to CPU


def _number(value) -> float | None:
    """Unknown stays None. NaN or inf would make the Sidecar invalid JSON."""
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _hotwords_tokens(model, text: str) -> int:
    """Tokens of the hotwords as faster-whisper 1.2.1 encodes them (`get_prompt`: " " + text.strip())."""
    tokenizer = getattr(model, "hf_tokenizer", None)
    if tokenizer is None:  # never skip the check: the engine would cut a long list without a message
        raise ArchiveError("cannot count the hotwords tokens: the model has no tokenizer")
    return len(tokenizer.encode(" " + text.strip(), add_special_tokens=False).ids)


def _import_whisper_model():
    os.environ["HF_HUB_OFFLINE"] = "1"  # second guard; the local folder path is the first
    try:
        import faster_whisper
    except ImportError as exc:
        raise ArchiveError(f"faster-whisper is not installed ({exc}); run: pip install -e '.[asr]'") from None
    return faster_whisper.WhisperModel, faster_whisper.__version__


def known_language_codes() -> frozenset[str]:
    """The codes faster-whisper 1.2.1 accepts (private list in its tokenizer module; the pin covers it)."""
    _import_whisper_model()  # offline guard and the "not installed" message
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    return frozenset(_LANGUAGE_CODES)


def check_language_codes(codes, known, source: str = "language", allow_auto: bool = False) -> None:
    """A code the engine does not know is an error: it must not change what an entry says it did (F1).

    `auto` means "detect": it is a value for `language`, never an item of the `languages` limit.
    """
    bad = [code for code in codes if code not in known and not (allow_auto and code == "auto")]
    if bad:
        raise ArchiveError(f"{source}: unknown language code {', '.join(repr(c) for c in bad)} "
                           f"(Whisper codes are two or three letters such as fi, cs, sk, en)")


class _DetectionProxy:
    """Stands in for `WhisperModel.model`, a read-only ctranslate2 object that cannot be patched.

    Everything is passed on. `detect_language` is the one change: it keeps only the allowed languages
    (when there are any) and logs each decision, so `benchmark` can show what the engine chose per window.
    """

    def __init__(self, inner, allowed: tuple[str, ...]):
        self._inner = inner
        self.allowed = allowed
        self.log: list[dict] = []

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def detect_language(self, *args, **kwargs):
        results = self._inner.detect_language(*args, **kwargs)
        row = results[0]
        top = [(token[2:-2], float(prob)) for token, prob in row[:3]]
        if self.allowed:
            kept = [(token, prob) for token, prob in row if token[2:-2] in self.allowed]
            if not kept:  # nothing allowed in the ranking: never fall back to "any language"
                raise RuntimeError(f"no allowed language ({', '.join(self.allowed)}) in the detection result")
            results = [kept] + list(results[1:])
        self.log.append({"used": results[0][0][0][2:-2], "top": top, "start": None})
        return results


class FasterWhisperBackend:
    """Loads one model once; `transcribe` runs it on one file. It never touches Records."""

    engine = "faster-whisper"

    def __init__(self, config: AsrConfig, notice: Callable[[str], None] = print,
                 whisper_model=None, engine_version: str | None = None, trace: bool = False,
                 language_codes=None, hotwords: str | None = None, name_list_sha256: str | None = None):
        """`hotwords` is the string built from the Name list, with the sha256 of the list file.

        The backend never reads the Archive. With hotwords, the token count is checked after the
        load with the model's own tokenizer; over the cap the backend raises `HotwordsTooLong`.
        """
        if bool(hotwords) != bool(name_list_sha256):
            raise ValueError("hotwords and name_list_sha256 go together")
        model_path = config.model_path()
        weights = model_path / "model.bin"
        missing = missing_model_files(model_path)
        if missing:
            raise ArchiveError(f"no model at {model_path} (missing: {', '.join(missing)}). The code never "
                               f"downloads a model. Download it by hand: {download_hint(config.model, model_path)}")
        if whisper_model is None:
            whisper_model, engine_version = _import_whisper_model()
            language_codes = known_language_codes()
        if language_codes is not None:  # a test double passes its own list or none; checked before any load
            check_language_codes([config.language], language_codes, "language", allow_auto=True)
            check_language_codes(config.languages, language_codes, "languages")
        self.engine_version = engine_version or "unknown"
        # faster-whisper imports its runtime. Avoid loading an optional dependency
        # for a fake backend or guessing the version from another installation.
        version = getattr(sys.modules.get("ctranslate2"), "__version__", None)
        self.ctranslate2_version = version.strip() if isinstance(version, str) and version.strip() else "unknown"
        self.model = config.model
        self.settings = {"language": config.language, "multilingual": config.multilingual,
                         "beam_size": config.beam_size, "vad_filter": config.vad_filter}
        if config.languages:
            self.settings["languages"] = list(config.languages)
        if not config.condition_on_previous_text:  # stored only when it differs from the engine default (on)
            self.settings["condition_on_previous_text"] = False
        if hotwords:  # stored only when on: no key means the Name list was not used
            self.settings["hotwords"] = hotwords
            self.settings["name_list_sha256"] = name_list_sha256
        self._hotwords = hotwords or None
        self.hotwords_tokens: int | None = None
        self._trace = trace
        self._proxy: _DetectionProxy | None = None
        self._config = config
        try:
            self.model_sha256, _ = store.hash_file(weights)
        except OSError as exc:
            raise ArchiveError(f"cannot read {weights}: {exc}") from None

        devices = ("cuda", "cpu") if config.device == "auto" else (config.device,)
        if "cuda" in devices:
            preload_cuda_wheels()
        for device in devices:
            compute_type = DEFAULT_COMPUTE[device] if config.compute_type == "auto" else config.compute_type
            try:
                model = whisper_model(str(model_path), device=device, compute_type=compute_type,
                                      local_files_only=True)
                if device == "cuda":
                    self._warm_up(model)  # on WSL a missing cuBLAS/cuDNN shows only at the first inference
            except Exception as exc:  # ctranslate2 raises RuntimeError/ValueError; any failure counts
                reason = f"{type(exc).__name__}: {exc}"[:300]
                if device == devices[-1]:
                    raise ArchiveError(f"cannot load the model on {device}/{compute_type}: {reason}") from None
                cpu_type = DEFAULT_COMPUTE["cpu"] if config.compute_type == "auto" else config.compute_type
                notice(f"warning: CUDA not usable ({reason}); using CPU {cpu_type}, which is much slower")
                continue
            if self._hotwords:
                self.hotwords_tokens = _hotwords_tokens(model, self._hotwords)
                names.check_tokens(self.hotwords_tokens)
            if (config.languages or trace) and hasattr(model, "model"):
                self._proxy = _DetectionProxy(model.model, config.languages)
                model.model = self._proxy
            self._model, self.device, self.compute_type = model, device, compute_type
            return

    def _warm_up(self, model) -> None:
        import numpy  # comes with faster-whisper

        segments, _ = model.transcribe(numpy.zeros(16000, dtype=numpy.float32), language=self._language(),
                                       beam_size=1, vad_filter=False)
        list(segments)

    def _language(self) -> str | None:
        return None if self._config.language == "auto" else self._config.language

    def transcribe(self, audio: Path, *, vad_filter: bool | None = None, language: str | None = None,
                   multilingual: bool | None = None, hotwords: bool | None = None) -> list[asr.Segment]:
        """Builds the full list here: decode and CUDA errors appear while the generator runs.

        `vad_filter`, `language`, `multilingual` and `hotwords` (on or off) are for `benchmark` only.
        `transcribe` never passes them, so `settings` (copied into permanent entries) always matches the run.
        `last_durations` holds (audio seconds, seconds after VAD) of the last call, None when unknown.
        `last_trace` lists the language decisions of the last call (empty unless the proxy is installed):
        {"used", "top": [(code, probability) x3], "start": first segment time of that window}.
        """
        self.last_durations: tuple[float | None, float | None] = (None, None)
        self.last_language: tuple[str | None, float | None] = (None, None)  # (code, probability) the engine reports
        self.last_trace: list[dict] = []
        vad = self._config.vad_filter if vad_filter is None else vad_filter
        lang = self._language() if language is None else (None if language == "auto" else language)
        multi = self._config.multilingual if multilingual is None else multilingual
        if hotwords and not self._hotwords:
            raise ValueError("hotwords on, but this backend was loaded without a Name list")
        hints = self._hotwords if hotwords is None or hotwords else None
        proxy = self._proxy
        if proxy is not None:
            proxy.log.clear()  # for language="auto" the detection runs inside this call, before the first segment
        segments, info = self._model.transcribe(str(audio), language=lang, multilingual=multi,
                                                beam_size=self._config.beam_size, vad_filter=vad,
                                                condition_on_previous_text=self._config.condition_on_previous_text,
                                                hotwords=hints)
        out, seen = [], 0
        for s in segments:
            if proxy is not None and len(proxy.log) > seen:
                proxy.log[-1]["start"] = float(s.start)  # the newest decision belongs to this window
                seen = len(proxy.log)
            out.append(asr.Segment(float(s.start), float(s.end), s.text, _number(s.avg_logprob),
                                   _number(s.no_speech_prob)))
        if proxy is not None:
            self.last_trace = [dict(entry) for entry in proxy.log]
        self.last_language = (getattr(info, "language", None), _number(getattr(info, "language_probability", None)))
        self.last_durations = (_number(getattr(info, "duration", None)),
                               _number(getattr(info, "duration_after_vad", None)))
        return out
