"""`benchmark`: compare models and VAD on chosen Records (ADR 0004, M2 slice s2g; WER in M3 slice B).

The report holds transcript text, so it is a mode-600 file in a mode-700 folder
under the State root. Stdout gets counts, timings and WER numbers only. Nothing here
writes a Record, takes the archive lock or appends to changes.jsonl. Neither stdout nor
the report holds Correction text.
"""

from __future__ import annotations

import gc
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import asr, backup_log, correct, store, wer
from . import records as rec
from . import asr_faster_whisper as fw
from .archive import Archive, ArchiveError

PRIVATE_NOTE = ("Contains transcript text. Private: read it locally; "
                "do not paste it into a coding assistant, an issue or a log.")


@dataclass
class Clip:
    record_id: str
    path: Path
    source: str
    recorded_at: str | None
    duration: float | None  # from the Record (WAV only); the engine's value wins
    correction_id: str | None = None  # the newest Correction: the WER reference
    correction_date: str = ""  # its created_at date: Corrections before 2026-11-28 may hold standard Finnish
    reference: str | None = field(default=None, repr=False)  # its text; never printed
    chain_model: str | None = None  # model of the Transcription that the Correction chain starts from


@dataclass(frozen=True)
class Setup:
    """One language setting to compare: a fixed code or auto, with or without a new detection per window."""
    language: str
    multilingual: bool

    @property
    def label(self) -> str:
        return self.language + ("+multi" if self.multilingual else "")


@dataclass
class Run:
    record_id: str
    model: str
    vad: bool
    setup: str = ""
    device: str = ""
    compute_type: str = ""
    elapsed: float | None = None
    audio_seconds: float | None = None
    after_vad_seconds: float | None = None
    language: str = ""  # code the engine reports (with language=auto it is the detected one)
    language_probability: float | None = None
    trace: list = field(default_factory=list)  # language decisions per window (see backend.last_trace)
    segments: list[asr.Segment] = field(default_factory=list)
    error: str = ""
    strict: wer.Score | None = None  # None: no Correction, or the run failed
    norm: wer.Score | None = None

    def rtf(self) -> float | None:
        if self.elapsed is None or not self.audio_seconds:
            return None
        return self.elapsed / self.audio_seconds


@dataclass
class ModelLoad:
    model: str
    device: str = ""
    compute_type: str = ""
    engine_version: str = ""
    model_sha256: str | None = None
    load_seconds: float | None = None
    error: str = ""


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def prepare_clips(archive: Archive, ids: list[str]) -> list[Clip]:
    """Every clip must exist and match its hash before any model loads."""
    clips, problems = [], []
    for rec_id in dict.fromkeys(ids):
        path = rec.find_record_path(archive, rec_id)
        if path is None:
            problems.append(f"{rec_id}: no such Record")
            continue
        try:
            record = rec.load_record(path)
        except rec.RecordError as exc:
            problems.append(f"{rec_id}: {exc}")
            continue
        audio = record["audio"]
        original = archive.root / audio["relative_path"]
        try:
            sha, size = store.hash_file(original)
        except OSError:
            problems.append(f"{rec_id}: Original missing or unreadable")
            continue
        if sha != audio["sha256"] or size != audio["size_bytes"]:
            problems.append(f"{rec_id}: Original does not match its hash; run verify")
            continue
        source = record["sources"][0].get("source_filename", "") if record["sources"] else ""
        clip = Clip(rec_id, original, source, record["time"].get("recorded_at_candidate"),
                    audio.get("duration_seconds"))
        if record["corrections"]:  # never a Transcription: that would score ASR against ASR
            newest = record["corrections"][-1]
            clip.correction_id, clip.reference = newest["id"], newest["text"]
            clip.correction_date = str(newest.get("created_at", ""))[:10]
            root = correct.chain_root(record)
            clip.chain_model = next((t.get("model") for t in record["transcriptions"] if t["id"] == root), None)
        clips.append(clip)
    if problems:
        raise ArchiveError("benchmark stopped before any ASR: " + "; ".join(problems))
    return clips


def check_models(configs: list[fw.AsrConfig]) -> None:
    """A missing model must stop the run before a long pass with another model."""
    missing = [f"{c.model}: {fw.download_hint(c.model, c.model_path())}"
               for c in configs if fw.missing_model_files(c.model_path())]
    if missing:
        raise ArchiveError("model not downloaded (the code never downloads a model). Download by hand: "
                           + "; ".join(missing))


def _fmt(value: float | None, digits: int = 1) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _detected(run: Run) -> str:
    """" - engine language: cs (0.93)" for a run; empty when the engine reported none."""
    if not run.language:
        return ""
    prob = f" ({run.language_probability:.2f})" if run.language_probability is not None else ""
    return f", engine language {run.language}{prob}"


def _window_line(window: dict) -> str:
    """One language decision: where the window starts, the language used, the three most likely."""
    start = "-" if window.get("start") is None else _clock(window["start"])
    top = ", ".join(f"{code} {prob:.2f}" for code, prob in window["top"])
    return f"- window from `{start}`: used {window['used']}; most likely {top}"


def _vad(on: bool) -> str:
    return "on" if on else "off"


def _line(run: Run) -> str:
    """Counts, timings and WER numbers only. Never transcript or Correction text."""
    parts = [run.record_id, run.model, f"VAD {_vad(run.vad)}"]
    if run.error:
        return "  ".join(parts + ["error", f"({run.error})"])
    parts += [f"{run.device}/{run.compute_type}", f"{_fmt(run.elapsed)}s",
              f"RTF {_fmt(run.rtf(), 2)}", f"{len(run.segments)} segment(s)"]
    if run.strict is not None:
        parts += [f"WER {run.strict}", f"norm {run.norm}"]
    return "  ".join(parts)


def run_text(segments: list[asr.Segment]) -> str:
    """The run's text, joined as transcribe joins a Transcription's text."""
    return " ".join(s.text.strip() for s in segments if s.text.strip())


def _score(run: Run, clip: Clip) -> None:
    if clip.reference is None:
        return
    text = run_text(run.segments)
    run.strict = wer.score(clip.reference, text)
    run.norm = wer.score(clip.reference, text, normalised=True)


def wer_totals(clips: list[Clip], runs: list[Run]) -> tuple[list[str], dict[tuple, tuple[wer.Score, wer.Score]]]:
    """Totals per (model, setup, VAD) group over the same clips for every group.

    A clip counts when it has a Correction and a good run in every group that has at least one good run
    (a model that did not load, or a group cut off by Ctrl-C, does not shrink the set to nothing).
    """
    groups = list(dict.fromkeys((r.model, r.setup, r.vad) for r in runs if not r.error))
    good = {(r.record_id, r.model, r.setup, r.vad): r for r in runs if not r.error and r.strict is not None}
    common = [c.record_id for c in clips if c.reference is not None
              and all((c.record_id,) + g in good for g in groups)]
    totals = {g: (wer.total(good[(i,) + g].strict for i in common), wer.total(good[(i,) + g].norm for i in common))
              for g in groups}
    return common, totals


def _total_lines(clips: list[Clip], runs: list[Run]) -> list[str]:
    if not any(c.reference is not None for c in clips):
        return ["WER: no Record has a Correction"]
    common, totals = wer_totals(clips, runs)
    return [f"total {model}  setup {setup}  VAD {_vad(vad)}  WER {strict}  norm {norm}  "
            f"over {len(common)} of {len(clips)} clip(s)" for (model, setup, vad), (strict, norm) in totals.items()]


def run_benchmark(archive: Archive, ids: list[str], configs: list[fw.AsrConfig], vads: list[bool],
                  notice: Callable[[str], None] = print, whisper_model=None,
                  engine_version: str | None = None, report_dir: Path | None = None,
                  setups: list[Setup] | None = None, language_codes=None) -> Path:
    """Load each model once, run every clip with each VAD setting, write the report.

    Ctrl-C writes a partial report marked INTERRUPTED, then propagates.
    """
    clips = prepare_clips(archive, ids)
    check_models(configs)
    setups = setups or [Setup(configs[0].language, configs[0].multilingual)]
    known = fw.known_language_codes() if whisper_model is None else language_codes  # test doubles pass theirs
    if known is not None:  # a typo must stop the run now, not show as a load error per model (F1)
        fw.check_language_codes([s.language for s in setups], known, "--language", allow_auto=True)
        for config in configs:
            fw.check_language_codes(config.languages, known, "languages")
    started_at = _now()
    loads: list[ModelLoad] = []
    runs: list[Run] = []
    interrupted = False
    try:
        for config in configs:
            load = ModelLoad(config.model)
            loads.append(load)
            notice(f"loading {config.model} (device {config.device})")
            t0 = time.monotonic()
            try:
                backend = fw.FasterWhisperBackend(config, notice=notice, whisper_model=whisper_model,
                                                  engine_version=engine_version, trace=True,
                                                  language_codes=language_codes)
            except ArchiveError as exc:
                load.error = str(exc)[:300]
                notice(f"{config.model}  load error ({load.error})")
                runs.extend(Run(c.record_id, config.model, v, s.label, error="model did not load")
                            for s in setups for v in vads for c in clips)
                continue
            load.load_seconds = time.monotonic() - t0
            load.device, load.compute_type = backend.device, backend.compute_type
            load.engine_version, load.model_sha256 = backend.engine_version, backend.model_sha256
            notice(f"{config.model} on {backend.device}/{backend.compute_type}, loaded in {load.load_seconds:.1f}s")
            for setup in setups:
                for vad in vads:
                    for clip in clips:
                        run = Run(clip.record_id, config.model, vad, setup.label, backend.device, backend.compute_type)
                        t0 = time.monotonic()
                        try:
                            run.segments = backend.transcribe(clip.path, vad_filter=vad, language=setup.language,
                                                              multilingual=setup.multilingual)
                            run.elapsed = time.monotonic() - t0
                            audio, after = backend.last_durations
                            run.audio_seconds = audio if audio is not None else clip.duration
                            run.after_vad_seconds = after
                            run.language, run.language_probability = (backend.last_language[0] or ""), backend.last_language[1]
                            run.trace = backend.last_trace
                            _score(run, clip)
                        except Exception as exc:  # KeyboardInterrupt is not caught here
                            run.error = f"{type(exc).__name__}: {exc}"[:300]
                        runs.append(run)
                        notice(_line(run))
            del backend
            gc.collect()  # free GPU memory before the next model
    except KeyboardInterrupt:
        interrupted = True
    for line in _total_lines(clips, runs):
        notice(line)
    text = render(clips, configs, vads, loads, runs, started_at, interrupted, setups)
    path = write_report(text, report_dir)
    if interrupted:
        notice(f"interrupted: partial report written to {path}")
        raise KeyboardInterrupt
    return path


def render(clips: list[Clip], configs: list[fw.AsrConfig], vads: list[bool], loads: list[ModelLoad],
           runs: list[Run], started_at: str, interrupted: bool = False, setups: list[Setup] | None = None) -> str:
    base = configs[0]
    setups = setups or [Setup(base.language, base.multilingual)]
    out = [f"# ASR benchmark {started_at}", "", f"**{PRIVATE_NOTE}**", ""]
    if interrupted:
        out += ["**INTERRUPTED: this report is partial.**", ""]
    out += [f"- Records: {len(clips)}; models: {', '.join(c.model for c in configs)}; "
            f"VAD: {', '.join(_vad(v) for v in vads)}",
            f"- language setups: {', '.join(s.label for s in setups)} (+multi = new detection for every 30 s window)"
            + (f"; detection limited to {', '.join(base.languages)}" if base.languages else ""),
            f"- beam {base.beam_size}, device setting {base.device}, "
            f"condition on previous text: {'on' if base.condition_on_previous_text else 'off'}",
            "- RTF = ASR seconds / audio seconds (lower is faster). Load time is not in RTF.",
            "- Times are wall-clock on this PC; the first run of a model can be slower, and the first VAD-on run also loads the VAD model.",
            "- WER is against the newest Correction of each Record, as rate (word errors/words in the Correction). "
            "WER counts case and punctuation; WER norm does not (punctuation only at word ends). "
            "Colloquial words, digits, compounds and fillers are never changed. Words in ( ) count; the ( ) do not.",
            "- A Correction made from one model's text favours that model; treat a small lead for that model as unproven.",
            ""]
    common, totals = wer_totals(clips, runs)
    with_correction = sum(c.reference is not None for c in clips)
    out += [f"- WER totals: sum of word errors / sum of words over {len(common)} of {len(clips)} clip(s): "
            f"those with a Correction ({with_correction}) and a good run in every group.", "",
            "## Models", "", "| model | device | compute | load s | engine | model.bin sha256 | error |",
            "|---|---|---|---|---|---|---|"]
    for load in loads:
        out.append(f"| {load.model} | {load.device or '-'} | {load.compute_type or '-'} | "
                   f"{_fmt(load.load_seconds)} | {load.engine_version or '-'} | "
                   f"{(load.model_sha256 or '-')[:12]} | {_cell(load.error)} |")
    out += ["", "## Summary", "",
            "| model | setup | VAD | device | runs ok | errors | audio s | after VAD s | ASR s | RTF | WER | WER norm |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for load, setup, vad in ((l, s, v) for l in loads for s in setups for v in vads):
        group = [r for r in runs if r.model == load.model and r.setup == setup.label and r.vad == vad]
        ok = [r for r in group if not r.error]
        audio = _sum(r.audio_seconds for r in ok)
        after = _sum(r.after_vad_seconds for r in ok)
        asr_s = _sum(r.elapsed for r in ok)
        rtf = asr_s / audio if audio and asr_s is not None else None
        strict, norm = totals.get((load.model, setup.label, vad), ("-", "-"))
        out.append(f"| {load.model} | {setup.label} | {_vad(vad)} | {load.device or '-'} | {len(ok)} | "
                   f"{len(group) - len(ok)} | {_fmt(audio)} | {_fmt(after)} | {_fmt(asr_s)} | {_fmt(rtf, 2)} | "
                   f"{strict} | {norm} |")
    for clip in clips:
        out += ["", f"## {clip.record_id}", "",
                f"Original {clip.source or '-'}; recorded {clip.recorded_at or 'unknown'}.", "",
                _reference_line(clip), "",
                "| model | setup | VAD | device | ASR s | RTF | audio s | after VAD s | segments | mean avg_logprob "
                "| WER | WER norm |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        mine = [r for r in runs if r.record_id == clip.record_id]
        for r in mine:
            if r.error:
                out.append(f"| {r.model} | {r.setup} | {_vad(r.vad)} | - | error: {_cell(r.error)} | | | | | | | |")
                continue
            logprobs = [s.avg_logprob for s in r.segments if s.avg_logprob is not None]
            mean = sum(logprobs) / len(logprobs) if logprobs else None
            out.append(f"| {r.model} | {r.setup} | {_vad(r.vad)} | {r.device}/{r.compute_type} | {_fmt(r.elapsed)} | "
                       f"{_fmt(r.rtf(), 2)} | {_fmt(r.audio_seconds)} | {_fmt(r.after_vad_seconds)} | "
                       f"{len(r.segments)} | {_fmt(mean, 2)} | {r.strict or '-'} | {r.norm or '-'} |")
        for r in mine:
            if r.error:
                continue
            out += ["", f"### {r.model}, setup {r.setup}, VAD {_vad(r.vad)}{_detected(r)}", ""]
            out += [_window_line(w) for w in r.trace]
            if not r.segments:
                out.append("(no speech found)")
            for s in r.segments:
                out.append(f"- `{_clock(s.start)}-{_clock(s.end)}` {s.text.strip()}")
    return "\n".join(out) + "\n"


def _reference_line(clip: Clip) -> str:
    if clip.correction_id is None:
        return "No Correction: no WER."
    return (f"WER reference: Correction {clip.correction_id} of {clip.correction_date or 'unknown date'}; "
            f"its chain starts from a "
            f"{clip.chain_model or 'unknown-model'} Transcription.")


def _sum(values) -> float | None:
    values = [v for v in values if v is not None]
    return sum(values) if values else None


def _cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def _clock(seconds: float) -> str:
    minutes, rest = divmod(seconds, 60)
    return f"{int(minutes)}:{rest:04.1f}"


def report_folder(report_dir: Path | None = None) -> Path:
    """Mode 700. mkdir's mode is masked by umask and ignored for an existing folder, so chmod."""
    folder = report_dir if report_dir is not None else backup_log.state_root() / "benchmarks"
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    return folder


def write_report(text: str, report_dir: Path | None = None) -> Path:
    """A new mode-600 file every run; an older report is never overwritten."""
    folder = report_folder(report_dir)
    stem = "benchmark-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    for n in range(1, 1000):
        path = folder / (stem + (f"-{n}" if n > 1 else "") + ".md")
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)  # umask cannot widen it, but be explicit
            handle.write(text)
        return path
    raise ArchiveError(f"cannot pick a new report name in {folder}")


def parse_list(text: str, what: str) -> list[str]:
    items = list(dict.fromkeys(part.strip() for part in text.split(",") if part.strip()))
    if not items:
        raise ArchiveError(f"--{what} needs at least one value")
    return items


def parse_vads(text: str) -> list[bool]:
    values = parse_list(text, "vad")
    bad = [v for v in values if v not in ("on", "off")]
    if bad:
        raise ArchiveError(f"--vad takes on and/or off, not {', '.join(bad)}")
    return [v == "on" for v in values]


def configs_for(models: list[str], device: str | None, languages: list[str] | None = None,
                condition_on_previous_text: bool | None = None) -> list[fw.AsrConfig]:
    """asr.toml and flags give the shared settings; only the model differs. `languages` limits detection."""
    return [fw.load_config({"model": m, "device": device, "languages": languages,
                            "condition_on_previous_text": condition_on_previous_text}) for m in models]


def parse_setups(language: str | None, multilingual: str | None, base: fw.AsrConfig) -> list[Setup]:
    """`--language fi,auto` x `--multilingual on,off`; a missing flag keeps the asr.toml value."""
    codes = parse_list(language, "language") if language else [base.language]
    if multilingual:
        values = parse_list(multilingual, "multilingual")
        bad = [v for v in values if v not in ("on", "off")]
        if bad:
            raise ArchiveError(f"--multilingual takes on and/or off, not {', '.join(bad)}")
        flags = [v == "on" for v in values]
    else:
        flags = [base.multilingual]
    return [Setup(code, flag) for code in codes for flag in flags]
