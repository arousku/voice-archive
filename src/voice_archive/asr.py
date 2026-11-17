"""ASR backend interface (ADR 0004). Backends turn one audio file into segments; they never touch Records."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol


class AsrError(Exception):
    """The backend could not transcribe this file. The Record becomes `failed` (if it has no Transcription)."""


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str
    avg_logprob: float | None = None  # unknown stays None (JSON null), never 0
    no_speech_prob: float | None = None


class Backend(Protocol):
    """What `transcribe` needs from an engine. Attributes describe the loaded model, not the request."""

    engine: str
    engine_version: str
    model: str
    model_sha256: str | None
    device: str
    compute_type: str
    settings: dict
    # Optional: `last_language` = (code, probability) the engine reported for the last call. When it has a
    # code, the entry stores it as `language`.

    def transcribe(self, audio: Path) -> list[Segment]: ...


@dataclass
class DummyBackend:
    """Test double. `script` maps an audio sha256 to segments, or to an exception to raise.

    Not reachable from the command line: a Transcription is permanent, so a dummy
    entry in a real Archive could never be removed.
    """

    script: dict[str, list[Segment] | BaseException] = field(default_factory=dict)
    default: list[Segment] = field(default_factory=list)
    on_transcribe: Callable[[Path], None] | None = None
    engine: str = "dummy"
    engine_version: str = "0"
    model: str = "dummy-model"
    model_sha256: str | None = None
    device: str = "cpu"
    compute_type: str = "none"
    settings: dict = field(default_factory=lambda: {"language": "fi"})
    last_language: tuple[str | None, float | None] = (None, None)  # (code, probability) of the last call
    calls: list[Path] = field(default_factory=list)

    def transcribe(self, audio: Path) -> list[Segment]:
        self.calls.append(audio)
        if self.on_transcribe is not None:
            self.on_transcribe(audio)
        result = self.script.get(audio.stem, self.default)
        if isinstance(result, BaseException):
            raise result
        return list(result)
