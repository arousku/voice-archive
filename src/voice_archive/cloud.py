"""The cloud path of `va items` (ADR 0006, slice 1c): items.toml, the key check, the Node helper, cloud-sends.jsonl.

The switch `cloud` is off by default and no command flag turns it on (plan Q3). Python never talks to Privatemode
itself: the Node helper `node/privatemode/send_one.mjs` does the attestation and the encryption (plan Q8). Nothing
here prints or logs text, an answer body, the helper's stderr or the key.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import tomllib
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import backup_log, todo_pass
from .archive import ArchiveError

CONFIG_NAME = "items.toml"
KEY_NAME = "privatemode.key"
SEND_LOG_NAME = "cloud-sends.jsonl"
TEMPERATURE = 0.2  # Privatemode raises a lower value to 0.2 (ADR 0006 Q10); fixed in code, not in items.toml
REASONING_LEVELS = ("none", "low", "medium", "high", "max")
KILL_MARGIN_SECONDS = 10  # Python kills the helper this long after its own timeout
HELPER = Path(__file__).resolve().parents[2] / "node" / "privatemode" / "send_one.mjs"
INSTALL_HINT = f"cd {HELPER.parent} && npm ci"

# Helper exit codes (send_one.mjs). Any other code is "other".
EXIT_KINDS = {3: "offline", 4: "attestation", 5: "timeout", 6: "api", 7: "setup"}
# Kinds that send the rest of the run to the local model. "bad_answer" affects one Record only (plan Q5).
RUN_KINDS = {"offline", "attestation", "timeout", "api", "setup", "other"}


@dataclass(frozen=True)
class ItemsConfig:
    cloud: bool = False
    cloud_model: str = "glm-5.3-flash"
    reasoning: str = "none"
    local_model: str = "qwen3:14b"
    ollama_host: str = "http://127.0.0.1:11434"
    timeout_seconds: int = 120
    todo_pass: bool = False  # ADR 0008 Q6: the Todo pass; sends only with cloud = true too (ADR 0006 Q1)


_TYPES = {"cloud": bool, "cloud_model": str, "reasoning": str, "local_model": str, "ollama_host": str,
          "timeout_seconds": int, "todo_pass": bool}


def config_path() -> Path:
    return backup_log.state_root() / CONFIG_NAME


def _checked(data: dict, source: str) -> dict:
    """Unknown keys and wrong types are errors, as in asr.toml. A bool is not an int here."""
    out = {}
    for key, value in data.items():
        if key not in _TYPES:
            raise ArchiveError(f"{source}: unknown key {key!r} (known: {', '.join(_TYPES)})")
        wanted = _TYPES[key]
        if type(value) is not wanted:
            raise ArchiveError(f"{source}: {key} must be a {wanted.__name__}")
        out[key] = value
    for key in ("cloud_model", "local_model"):
        if key in out and not out[key].strip():
            raise ArchiveError(f"{source}: {key} must not be empty")
    if "reasoning" in out and out["reasoning"] not in REASONING_LEVELS:
        raise ArchiveError(f"{source}: reasoning must be one of {', '.join(REASONING_LEVELS)}")
    if "timeout_seconds" in out and not 1 <= out["timeout_seconds"] <= 3600:
        raise ArchiveError(f"{source}: timeout_seconds must be 1 to 3600")
    return out


def load_config(path: Path | None = None) -> ItemsConfig:
    """Defaults, then `<State root>/items.toml` if it exists. The Ollama host must be this machine."""
    from .items import ItemsError, check_host  # items imports this module

    path = path if path is not None else config_path()
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return ItemsConfig()
    except OSError as exc:
        raise ArchiveError(f"cannot read {path}: {exc}") from None
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ArchiveError(f"{path}: not valid TOML: {exc}") from None
    config = replace(ItemsConfig(), **_checked(data, str(path)))
    try:
        check_host(config.ollama_host)
    except ItemsError as exc:
        raise ArchiveError(f"{path}: ollama_host {exc}") from None
    return config


def key_path() -> Path:
    return backup_log.state_root() / KEY_NAME


def check_key(path: Path | None = None) -> Path:
    """Stop before any send when the key is missing, empty or readable by group or others (ADR 0006 Q3).

    Reads only the file's mode and size, never the key.
    """
    path = path if path is not None else key_path()
    try:
        info = path.stat()
    except FileNotFoundError:
        raise ArchiveError(f"cloud = true, but the key file {path} is missing; no Record was sent") from None
    except OSError as exc:
        raise ArchiveError(f"cannot read the key file {path}: {exc}") from None
    if not stat.S_ISREG(info.st_mode):
        raise ArchiveError(f"the key file {path} is not a regular file; no Record was sent")
    if info.st_mode & 0o077:
        raise ArchiveError(f"the key file {path} is readable by group or others; run: chmod 600 {path}")
    if info.st_size == 0:
        raise ArchiveError(f"the key file {path} is empty; no Record was sent")
    return path


def send_log_path() -> Path:
    return backup_log.state_root() / SEND_LOG_NAME


def check_send_log(path: Path | None = None) -> Path:
    """A send log with group or other bits stops the run before any send (plan Q7)."""
    path = path if path is not None else send_log_path()
    try:
        info = path.lstat()
    except FileNotFoundError:
        return path
    except OSError as exc:
        raise ArchiveError(f"cannot read {path}: {exc}") from None
    if not stat.S_ISREG(info.st_mode):
        raise ArchiveError(f"{path} is not a regular file; no Record was sent")
    if info.st_mode & 0o077:
        raise ArchiveError(f"{path} is readable by group or others; run: chmod 600 {path}")
    return path


def append_send(path: Path, line: dict) -> None:
    """One line per cloud attempt. Created with mode 600. Holds ids, counts and kinds, never text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        if os.fstat(fd).st_mode & 0o077:
            raise ArchiveError(f"{path} is readable by group or others; run: chmod 600 {path}")
        os.write(fd, (json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)


class CloudError(Exception):
    """One cloud attempt failed. `kind` is a word, never a message from the helper or the API."""

    def __init__(self, kind: str, attestation: str = "unknown"):
        super().__init__(kind)
        self.kind = kind
        self.attestation = attestation


@dataclass(frozen=True)
class SendResult:
    content: str | None
    finish_reason: str | None
    tokens_in: int | None
    tokens_out: int | None
    attestation: str


def default_helper_command() -> list[str]:
    return ["node", str(HELPER)]


def _int_or_none(value) -> int | None:
    return value if type(value) is int else None


def helper_sender(key: Path, timeout_seconds: int, command: list[str] | None = None,
                  kill_after: float | None = None) -> Callable[[dict], SendResult]:
    """A function that runs the helper once per payload. Raises CloudError; never shows stderr (it is dropped)."""
    argv = (command if command is not None else default_helper_command()) + [str(key), str(timeout_seconds)]
    kill_after = kill_after if kill_after is not None else timeout_seconds + KILL_MARGIN_SECONDS

    def send(payload: dict) -> SendResult:
        try:
            done = subprocess.run(argv, input=json.dumps(payload).encode("utf-8"), stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=kill_after, check=False)
        except subprocess.TimeoutExpired:  # run() has killed the helper
            raise CloudError("timeout") from None
        except OSError:  # node is not installed, or the helper cannot start
            raise CloudError("setup") from None
        try:
            out = json.loads(done.stdout.decode("utf-8").strip().splitlines()[-1])
        except (UnicodeDecodeError, ValueError, IndexError):
            out = None
        out = out if isinstance(out, dict) else {}
        attestation = out.get("attestation") if out.get("attestation") in ("ok", "unknown") else "unknown"
        if done.returncode != 0:
            kind = EXIT_KINDS.get(done.returncode, "other")
            raise CloudError(kind, "failed" if kind == "attestation" else attestation)
        usage = out.get("usage") if isinstance(out.get("usage"), dict) else {}
        content = out.get("content")
        finish = out.get("finish_reason")
        return SendResult(content if isinstance(content, str) else None, finish if isinstance(finish, str) else None,
                          _int_or_none(usage.get("prompt_tokens")), _int_or_none(usage.get("completion_tokens")),
                          attestation)
    return send


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class CloudRoute:
    """What `run_items` needs for the cloud. `send` is the helper (or a fake in tests)."""

    model: str
    reasoning: str
    send: Callable[[dict], SendResult]
    log_path: Path
    now: Callable[[], str] = _now

    def payload(self, messages: list[dict], schema: dict) -> dict:
        """Only these five keys go to the helper, and the helper sends only these."""
        return {"model": self.model, "messages": messages, "reasoning_effort": self.reasoning,
                "temperature": TEMPERATURE,
                "response_format": {"type": "json_schema",
                                    "json_schema": {"name": "notes", "schema": schema, "strict": False}}}

    def call(self, record_id: str, messages: list[dict], schema: dict, parse: Callable[[str], dict]) \
            -> tuple[dict, tuple[int, int] | None]:
        """One attempt: (parsed answer, tokens). Always writes one send-log line, also when it fails.

        Raises CloudError; kind `bad_answer` when the helper succeeded but the answer is cut or not usable.
        """
        line = {"at": self.now(), "record": record_id, "model": self.model, "reasoning": self.reasoning,
                "tokens_in": None, "tokens_out": None, "attestation": "unknown", "error": None}
        try:
            result = self.send(self.payload(messages, schema))
            line.update(tokens_in=result.tokens_in, tokens_out=result.tokens_out, attestation=result.attestation)
            if result.content is None or result.finish_reason == "length":
                raise CloudError("bad_answer", result.attestation)
            try:
                data = parse(result.content)
            except ValueError:
                raise CloudError("bad_answer", result.attestation) from None
        except CloudError as exc:
            line.update(error=exc.kind, attestation=exc.attestation)
            raise
        except KeyboardInterrupt:
            line["error"] = "interrupted"  # the text may have left the machine: the line stays
            raise
        finally:
            append_send(self.log_path, line)
        tokens = (result.tokens_in, result.tokens_out) \
            if result.tokens_in is not None and result.tokens_out is not None else None
        return data, tokens


def todo_pass_route(notes_route: CloudRoute) -> CloudRoute:
    """The Todo-pass route (ADR 0008 Q7): the same key, helper and send log, with the frozen model and reasoning."""
    return replace(notes_route, model=todo_pass.MODEL, reasoning=todo_pass.REASONING)


def route(config: ItemsConfig, command: list[str] | None = None) -> CloudRoute | None:
    """The cloud route when the switch is on, after the key and send-log checks; None when it is off."""
    if not config.cloud:
        return None
    key = check_key()
    log = check_send_log()
    return CloudRoute(config.cloud_model, config.reasoning, helper_sender(key, config.timeout_seconds, command), log)
