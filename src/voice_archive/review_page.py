"""A session-only browser page for the owner's Item decisions (ADR 0007 R2)."""

from __future__ import annotations

import math
import os
import re
import secrets
import signal
from collections import deque
from dataclasses import replace
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from . import records, review, store
from .archive import Archive, ArchiveError

MEDIA_TYPES = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4"}
DECISIONS = {"accept": "accepted", "edit": "edited", "dismiss": "dismissed"}
STYLE = """
html { color-scheme: light dark; font: 1rem/1.5 system-ui, sans-serif }
body { max-width: 40rem; margin: 2rem auto; padding: 0 1rem }
h1 { margin-bottom: .25rem }
h2 { font-size: 1rem; margin-bottom: .25rem }
audio { width: 100% }
label { display: block; margin: 1rem 0 }
textarea { display: block; box-sizing: border-box; width: 100% }
textarea, select, button { font: inherit; padding: .3rem .6rem }
.actions { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: 1rem }
.span { white-space: pre-wrap; overflow-wrap: anywhere }
.notice { border-inline-start: .2rem solid; padding-inline-start: .75rem }
"""


def _original(archive: Archive, record_id: str) -> Path | None:
    sidecar = records.find_record_path(archive, record_id)
    if sidecar is None:
        return None
    try:
        record = records.load_record(sidecar)
        if record["id"] != record_id:
            return None
        path = store.find_original(archive, record["audio"]["sha256"])
        if path and path.suffix in MEDIA_TYPES and path.is_file() and path.resolve() == path:
            return path
    except (records.RecordError, OSError, RuntimeError):
        pass
    return None


def _media(entry: review.Entry, url: str, available: bool) -> str:
    if not available:
        return "<p>Original missing or unavailable.</p>"
    start, end = entry.item.get("start"), entry.item.get("end")
    if all(isinstance(t, (int, float)) and math.isfinite(t) for t in (start, end)) and 0 <= start < end:
        timing = f"Span audio {start:g}–{end:g} s"
        url += f"#t={start:g}"
    else:
        timing = "Span timing unavailable. Play the Original from the beginning."
    return f'<p>{timing}</p><audio controls preload="metadata" src="{escape(url)}"></audio>'


def _recorded_time_line(entry: review.Entry) -> str:
    value = entry.recorded_at
    # fromisoformat would invent midnight for a date without a time.
    if not isinstance(value, str) or len(value) <= 10:
        return "Recorded time unavailable."
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return "Recorded time unavailable."
    line = f"Recorded time: {stamp:%A} {stamp.isoformat(sep=' ', timespec='seconds')}"
    if stamp.utcoffset() is None:
        return line + " (unverified, UTC offset unavailable)"
    return line if entry.recorded_at_trusted else line + " (unverified)"


def _byte_range(header: str | None, size: int) -> tuple[int, int]:
    """Return inclusive endpoints for one byte range, or raise ValueError."""
    if header is None:
        return 0, size - 1
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", header)
    if not match:
        raise ValueError
    start, end = match.groups()
    if start:
        first, last = int(start), min(int(end), size - 1) if end else size - 1
    elif end:
        first, last = max(0, size - int(end)), size - 1
    else:
        raise ValueError
    if first > last:
        raise ValueError
    return first, last


class _Session(HTTPServer):
    timeout = 0.25

    def __init__(self, archive: Archive, queue: review.Queue):
        self.archive = archive
        self.entries = deque(queue.entries)
        self.record_ids = {entry.record_id for entry in queue.entries}
        self.unreadable = len(queue.unreadable)
        self.last = None
        self.step = 0
        self.notice = ""
        self.finished = False
        self.interrupted = False
        self.route = f"/{secrets.token_urlsafe(32)}/"
        super().__init__(("127.0.0.1", 0), _Request)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"

    def handle_error(self, request, client_address):
        # http.server's default prints stack traces to the terminal.
        pass

    def apply(self, action: str, fields: dict[str, list[str]]) -> None:
        self.step += 1
        self.notice = ""
        if action == "quit":
            self.finished = True
        elif action == "undo" and self.last is not None:
            entry, receipt = self.last
            review.undo(self.archive, receipt)
            self.last = None
            self.entries.appendleft(entry)
            self.notice = "Decision undone."
        elif action == "skip" and self.entries:
            self.entries.popleft()
            self.notice = "Item skipped."
        elif action in DECISIONS and self.entries:
            entry = self.entries[0]
            changes = {}
            if action == "edit":
                summary = fields.get("summary", [""])[0]
                changes = {"new_type": fields.get("type", [""])[0],
                           "new_summary": summary if summary != (entry.item.get("summary") or "") else None}
            seen = replace(entry.seen, item=entry.item, run=entry.run)
            receipt = review.decide(self.archive, entry.record_id, entry.item_id, seen, DECISIONS[action],
                                    by="owner", **changes)
            self.last = self.entries.popleft(), receipt
            self.notice = "Decision recorded."

    def render(self) -> bytes:
        notice = f'<p class="notice" role="status">{escape(self.notice)}</p>' if self.notice else ""
        warning = f"<p>Unreadable Records omitted: {self.unreadable}.</p>" if self.unreadable else ""
        body = "<p>No Items left in this session.</p>"
        buttons = ""
        if self.entries:
            entry = self.entries[0]
            item = entry.item
            audio_url = f"{self.route}audio/{entry.record_id}"
            media = _media(entry, audio_url, _original(self.archive, entry.record_id) is not None)
            types = review.REVIEW_TYPES + (("other",) if item["type"] == "other" else ())
            options = []
            for kind in types:
                selected = " selected" if kind == item["type"] else ""
                name = kind.capitalize()
                if kind == "other" and item.get("other_name"):
                    name += f" ({item['other_name']})"
                options.append(f'<option value="{kind}"{selected}>{escape(name)}</option>')
            stale = "<p>This Item is Stale. Its Transcription has been superseded.</p>" if entry.stale else ""
            summary = escape(item.get("summary") or "")
            body = f"""<p>{len(self.entries)} remaining · {escape(entry.record_id)} · {escape(entry.item_id)}</p>
{stale}
{media}
<h2>Span</h2><p class="span">{escape(item["span"])}</p>
<label>Type <select name="type">{''.join(options)}</select></label>
<p>{escape(_recorded_time_line(entry))}</p>
<label>Summary line <textarea name="summary" rows="2">{summary}</textarea></label>"""
            if not entry.stale:
                buttons = ('<button name="action" value="edit">Save edit</button>'
                           '<button name="action" value="accept">Accept</button>'
                           '<button name="action" value="dismiss">Dismiss</button>')
            buttons += '<button name="action" value="skip">Skip</button>'
        if self.last is not None:
            buttons += '<button name="action" value="undo">Undo last decision</button>'
        page = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Voice Archive review</title><style>{STYLE}</style>
<main><h1>Review Items</h1>{notice}{warning}
<form method="post" action="{self.route}">
<input type="hidden" name="step" value="{self.step}">
{body}
<div class="actions">{buttons}<button name="action" value="quit">Quit</button></div>
</form></main></html>"""
        return page.encode("utf-8")


class _Request(BaseHTTPRequestHandler):
    server: _Session
    timeout = 5

    def log_message(self, format, *args):
        pass

    def _headers(self, status: int, length: int, **headers: str) -> None:
        self.send_response_only(status)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "media-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()

    def send_error(self, code, message=None, explain=None):
        self.close_connection = True
        self._headers(code, 0)

    def _authorized(self) -> bool:
        if self.headers.get_all("Host") == [self.server.host] and self.path.startswith(self.server.route):
            return True
        self.send_error(403)
        return False

    def _html(self, body: bytes) -> None:
        self._headers(200, len(body), Content_Type="text/html; charset=utf-8")
        self.wfile.write(body)

    def do_GET(self):
        if not self._authorized():
            return
        route = self.path[len(self.server.route):]
        if route == "":
            self._html(self.server.render())
        elif route.startswith("audio/") and route[6:] in self.server.record_ids:
            self._audio(route[6:])
        else:
            self.send_error(404)

    def _audio(self, record_id: str) -> None:
        path = _original(self.server.archive, record_id)
        try:
            handle = path.open("rb") if path else None
        except OSError:
            handle = None
        if handle is None:
            self.send_error(404)
            return
        with handle:
            size = os.fstat(handle.fileno()).st_size
            requested = self.headers.get("Range")
            try:
                start, end = _byte_range(requested, size)
            except ValueError:
                self._headers(416, 0, Content_Range=f"bytes */{size}")
                return
            length = end - start + 1
            headers = {"Content_Type": MEDIA_TYPES[path.suffix], "Accept_Ranges": "bytes"}
            if requested is not None:
                headers["Content_Range"] = f"bytes {start}-{end}/{size}"
            self._headers(206 if requested is not None else 200, length, **headers)
            handle.seek(start)
            while length and (chunk := handle.read(min(store.CHUNK, length))):
                self.wfile.write(chunk)
                length -= len(chunk)

    def do_POST(self):
        if not self._authorized():
            return
        if self.path != self.server.route or self.headers.get_all("Origin") != [self.server.origin]:
            self.send_error(403)
            return
        lengths = self.headers.get_all("Content-Length", [])
        if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0])
                or int(lengths[0]) > 32768 or "Transfer-Encoding" in self.headers
                or self.headers.get_content_type() != "application/x-www-form-urlencoded"):
            self.send_error(400)
            return
        length = int(lengths[0])
        body = self.rfile.read(length)
        try:
            fields = parse_qs(body.decode("ascii"), keep_blank_values=True, max_num_fields=4, errors="strict")
        except ValueError:
            self.send_error(400)
            return
        action = fields.get("action", [""])[0]
        if (len(body) != length or any(len(values) != 1 for values in fields.values())
                or action not in (*DECISIONS, "skip", "undo", "quit")):
            self.send_error(400)
            return
        if fields.get("step") != [str(self.server.step)]:
            self.send_error(409)
            return
        try:
            self.server.apply(action, fields)
        except review.ReviewError as exc:
            self.server.notice = str(exc)
        except (ArchiveError, OSError):
            self.server.notice = "Archive write failed. Check the Record before trying again."
        if self.server.finished:
            self._html(b"<!doctype html><meta charset=utf-8><title>Voice Archive</title><p>Review closed.</p>")
        else:
            self._headers(303, 0, Location=self.server.route)


def run(archive: Archive, record_id: str | None) -> None:
    queue = review.queue(archive, record_id)
    try:
        with _Session(archive, queue) as server:
            def stop_after_request(_signal, _frame):
                server.interrupted = True

            previous = signal.signal(signal.SIGINT, stop_after_request)
            try:
                print(f"Open {server.origin}{server.route}", flush=True)
                print("Press Ctrl-C to stop review.", flush=True)
                while not (server.finished or server.interrupted):
                    server.handle_request()
            finally:
                signal.signal(signal.SIGINT, previous)
    except KeyboardInterrupt:
        print()
    except OSError as exc:
        raise ArchiveError(f"Could not start the local review server: {exc.strerror}") from None
