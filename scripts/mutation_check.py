"""Hand-listed mutation check. Copies the tree, breaks one line at a time, expects tests to fail.

Usage: python3 scripts/mutation_check.py [mutant-id ...]   (no ids: all mutants)
Runs on a copy in a temporary folder, so the real source is never changed.
A mutant that no test catches ("SURVIVED") marks a gap in the tests.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = "src/voice_archive"

# (id, file, old text (must occur exactly once), new text, expected to survive?)
MUTANTS = [
    ("store-skip-copy-hash-check", "store.py", "if digest.hexdigest() != sha256 or copied != size:", "if False:", False),
    ("store-skip-post-promote-verify", "store.py", "if verified_hash != sha256 or verified_size != size:", "if False:", False),
    ("store-keep-bad-copy", "store.py", "        final.unlink()\n", "        pass\n", False),
    ("store-trust-existing-original", "store.py", "if stored_hash != sha256 or stored_size != size:", "if False:", False),
    ("store-keep-staged-on-failure", "store.py", "            staged.unlink()\n", "            pass\n", False),
    ("store-keep-old-staging", "store.py", "            leftover.unlink()\n", "            pass\n", False),
    ("store-skip-fsync", "store.py", "            os.fsync(dst.fileno())\n", "            pass\n", True),
    ("import-no-dedupe", "importer.py", "    return all(a[k] == b[k] for k in keys)", "    return False", False),
    ("import-dedupe-ignores-mtime", "importer.py", 'keys = ("source_relative_path", "size_bytes", "file_mtime_raw")', 'keys = ("source_relative_path", "size_bytes")', False),
    ("import-allow-zero-byte", "importer.py", "if path.stat().st_size == 0:", "if False:", False),
    ("import-follow-symlinks", "importer.py", "if path.is_symlink():\n        return", "if False:\n        return", False),
    ("import-dry-run-writes", "importer.py", '    if dry_run:\n        return ItemResult(relative, "imported", "dry run", rec_id)', '    if False:\n        return ItemResult(relative, "imported", "dry run", rec_id)', False),
    ("import-ignore-collision", "importer.py", 'if record["audio"]["sha256"] != sha:', "if False:", False),
    ("import-allow-txt", "importer.py", '(".wav", ".mp3", ".m4a")', '(".wav", ".mp3", ".m4a", ".txt")', False),
    ("import-skip-lock", "importer.py", "        with writer_lock(archive):\n            store.clean_staging(archive)\n            run()", "        store.clean_staging(archive)\n        run()", False),
    ("records-candidate-is-end-time", "records.py", "recorded_at_candidate=start.isoformat(),", "recorded_at_candidate=mtime,", False),
    ("records-trust-any-mtime", "records.py", "return EARLIEST_PLAUSIBLE <= datetime.fromisoformat(file_mtime_raw) <= imported_at + timedelta(days=1)", "return True", False),
    ("records-last-name-wins", "records.py", "_, start, basis, status = starts[0]", "_, start, basis, status = starts[-1]", False),
    ("records-no-conflict-flag", "records.py", "recorded_at_conflict=len(walls) > 1,", "recorded_at_conflict=False,", False),
    ("records-trust-reset-clock", "records.py", "if wall.date() < clock.NAME_EARLIEST or start > imported_at + timedelta(days=1):", "if start > imported_at + timedelta(days=1):", False),
    ("records-trust-future-name", "records.py", "if wall.date() < clock.NAME_EARLIEST or start > imported_at + timedelta(days=1):", "if wall.date() < clock.NAME_EARLIEST:", False),
    ("clock-month-first", "clock.py", "day, month, year, hour, minute, second = (int(g) for g in match.groups())", "month, day, year, hour, minute, second = (int(g) for g in match.groups())", False),
    ("clock-always-winter", "clock.py", "return SUMMER if start <= instant < end else STANDARD", "return STANDARD", False),
    ("clock-change-at-midnight", "clock.py", "start = datetime.combine(spring, datetime.min.time()) + timedelta(hours=1)", "start = datetime.combine(spring, datetime.min.time())", False),
    ("clock-first-sunday", "clock.py", "last = date(year, month, 31)", "last = date(year, month, 7)", False),
    ("clock-accept-wav-names", "clock.py", r'\.mp3$"', r'\.(mp3|wav)$"', False),
    ("migrate-skip-log", "migrate.py", "        append_change(archive, {\"at\": _now(), \"command\": \"migrate\"", "        (lambda *a: None)(archive, {\"at\": _now(), \"command\": \"migrate\"", False),
    ("migrate-dry-run-writes", "migrate.py", "    if dry_run:\n        return [plan[:4] for plan in _plan(archive)]", "    if False:\n        return [plan[:4] for plan in _plan(archive)]", False),
    ("import-extends-v1", "importer.py", 'if record["schema_version"] != rec.RECORD_SCHEMA:', "if False:", False),
    ("verify-no-v1-note", "verify.py", "    if old_schema:\n", "    if False:\n", False),
    ("clock-ignore-checks", "clock.py", "    if inside:\n", "    if False:\n", False),
    ("clock-no-carry", "clock.py", "    if earlier:\n", "    if False:\n", False),
    ("clock-window-from-check-day", "clock.py", "        valid_from = last_change\n", "        valid_from = checked_on\n", False),
    ("clock-allow-late-valid-from", "clock.py", "    elif valid_from > checked_on:", "    elif False:", False),
    ("clock-allow-future-check", "clock.py", "    if checked_on > today:", "    if False:", False),
    ("clock-any-device-name", "clock.py", "    if not DEVICE_RE.match(device):", "    if False:", False),
    ("recompute-skip-log", "migrate.py", "        append_change(archive, {\"at\": _now(), \"command\": command,", "        (lambda *a: None)(archive, {\"at\": _now(), \"command\": command,", False),
    ("recompute-not-written", "migrate.py", "        record[\"time\"] = new_time\n        atomic_write_bytes(path, dumps_json(record))\n    return changed\n\n\ndef add_clock_check", "        pass\n    return changed\n\n\ndef add_clock_check", False),
    ("time-notes-silent", "migrate.py", "        if record[\"time\"].get(\"recorded_at_basis\") == clock.BASIS_CARRIED:", "        if False:", False),
    ("timeline-inside-archive", "timeline.py", "if root == archive_root or root.is_relative_to(archive_root) or archive_root.is_relative_to(root):", "if False:", False),
    ("timeline-no-resolve-check", "timeline.py", "    if not target.parent.resolve().is_relative_to(root):", "    if False:", False),
    ("timeline-unsafe-undated-name", "timeline.py", '    if not stem or "/" in stem or', "    if False and", False),
    ("timeline-keep-bad-chars", "timeline.py", '    stem = UNSAFE_CHARS.sub("_", stem).rstrip(" .")', "    stem = stem", False),
    ("timeline-rebuild-ignores-foreign", "timeline.py", "        if rebuild and unknown:", "        if False:", False),
    ("timeline-overwrite-foreign", "timeline.py", "            elif rel not in manifest and os.path.lexists(target):", "            elif False:", False),
    ("timeline-adopt-foreign-folder", "timeline.py", "        if any(root.iterdir()):", "        if False:", False),
    ("timeline-no-copy-mtime", "timeline.py", "                os.utime(tmp, (stamp, stamp))", "                pass", False),
    ("timeline-no-mtime-refresh", "timeline.py", "                    os.utime(target, (stamp, stamp))", "                    pass", False),
    ("timeline-hardlink", "timeline.py", '            shutil.copyfile(archive.root / record["audio"]["relative_path"], tmp)', '            os.link(archive.root / record["audio"]["relative_path"], tmp)', False),
    ("timeline-no-suffix", "timeline.py", "        while rel in layout:", "        while False:", False),
    ("timeline-no-prune", "timeline.py", "            folder.rmdir()", "            pass", False),
    ("timeline-keep-tmp", "timeline.py", "                (root / rel).unlink()  # our own", "                pass  # our own", False),
    ("timeline-always-save", "timeline.py", "        if manifest != saved:", "        if True:", False),
    ("timeline-skip-v1-check", "timeline.py", "        if record[\"schema_version\"] != rec.RECORD_SCHEMA:\n            raise TimelineError", "        if False:\n            raise TimelineError", False),
    ("cli-timeline-failure-fails", "cli.py", '        print(f"warning: Timeline not updated: {exc}")', "        raise", False),
    ("cli-ignore-no-timeline", "cli.py", "    if args.no_timeline:\n        return\n", "", False),
    ("records-short-id", "records.py", 'return "rec-" + sha256[:16]', 'return "rec-" + sha256[:12]', False),
    ("records-allow-traversal", "records.py", ' or ".." in PurePosixPath(rel).parts', "", False),
    ("records-fixed-month", "records.py", 'f"{imported_at:%m}"', '"01"', False),
    ("verify-skip-hash-compare", "verify.py", 'if sha != audio["sha256"] or size != audio["size_bytes"]:', "if False:", False),
    ("verify-skip-orphans", "verify.py", "if stored.is_file() and stored.resolve() not in referenced:", "if False:", False),
    ("verify-skip-missing", "verify.py", "if not original.is_file():", "if False:", False),
    ("archive-allow-git-repo", "archive.py", 'if (folder / ".git").exists():', "if False:", False),
    ("archive-allow-sync-folder", "archive.py", "if any(hint in part.lower() for hint in SYNC_FOLDER_HINTS):", "if False:", False),
    ("archive-no-lock", "archive.py", "fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)", "pass", False),
    ("cli-verify-always-ok", "cli.py", "return 1 if report.problems else 0", "return 0", False),
    ("cli-import-errors-ok", "cli.py", 'return 1 if counts.get("error") else 0', "return 0", False),
    ("backup-exit-3-ok", "backup.py", "    if result.returncode != 0:", "    if result.returncode not in (0, 3):", False),
    ("backup-ignore-exit", "backup.py", "    if result.returncode != 0:", "    if False:", False),
    ("backup-accept-empty-id", "backup.py", "return snapshot if isinstance(snapshot, str) and snapshot else None", "return snapshot", False),
    ("backup-keep-password-env", "backup.py", 'DROPPED_ENV = ("RESTIC_PASSWORD", "RESTIC_PASSWORD_COMMAND", "RESTIC_REPOSITORY", "RESTIC_REPOSITORY_FILE")', 'DROPPED_ENV = ("RESTIC_REPOSITORY", "RESTIC_REPOSITORY_FILE")', False),
    ("backup-keep-repo-env", "backup.py", 'DROPPED_ENV = ("RESTIC_PASSWORD", "RESTIC_PASSWORD_COMMAND", "RESTIC_REPOSITORY", "RESTIC_REPOSITORY_FILE")', 'DROPPED_ENV = ("RESTIC_PASSWORD", "RESTIC_PASSWORD_COMMAND")', False),
    ("backup-no-mode-check", "backup.py", "    if info.st_mode & 0o077:", "    if False:", False),
    ("backup-group-may-read", "backup.py", "    if info.st_mode & 0o077:", "    if info.st_mode & 0o007:", False),
    ("backup-no-regular-file-check", "backup.py", "    if not stat.S_ISREG(info.st_mode):", "    if False:", False),
    ("backup-no-lock", "backup.py", "    with arch.writer_lock(archive):\n        started", "    if True:\n        started", False),
    ("backup-relative-exclude", "backup.py", '"--exclude", str(root / arch.STAGING)', '"--exclude", "/" + arch.STAGING', False),
    ("backup-no-lock-exclude", "backup.py", ', "--exclude", str(root / arch.LOCK)', "", False),
    ("backup-time-after-restic", "backup.py", "        started = (now or (lambda: datetime.now(timezone.utc)))()\n        result = runner(backup_argv(archive.root, repo), env)", "        result = runner(backup_argv(archive.root, repo), env)\n        started = (now or (lambda: datetime.now(timezone.utc)))()", False),
    ("backup-trust-any-version", "backup.py", "ok = result.returncode == 0 and len(words) >= 2 and words[0] == tool", "ok = len(words) >= 2", False),
    ("backup-runner-traceback", "backup.py", "    except OSError as exc:\n        return RunResult(127", "    except ValueError as exc:\n        return RunResult(127", False),
    ("cli-backup-log-failure-ok", "cli.py", "Fix the State root and run backup again.\")\n        return 1", "Fix the State root and run backup again.\")\n        return 0", False),
    ("cli-backup-interrupt-silent", "cli.py", '        print("interrupted")\n        print(backup.NOT_PROTECTED)', '        print("interrupted")', False),
    ("cli-backup-failure-ok", "cli.py", "        print(backup.NOT_PROTECTED)\n        return 1\n    except KeyboardInterrupt:", "        print(backup.NOT_PROTECTED)\n        return 0\n    except KeyboardInterrupt:", False),
    ("rt-ignore-check", "restore_test.py", '        raise RestoreTestFailed(f"restic check exit', '        print(f"restic check exit', False),
    ("rt-ignore-restore-exit", "restore_test.py", '            raise RestoreTestFailed(f"restic restore exit', '            print(f"restic restore exit', False),
    ("rt-empty-snapshots-ok", "restore_test.py", "    if not isinstance(snapshots, list) or not snapshots:", "    if not isinstance(snapshots, list):", False),
    ("rt-any-snapshot-id", "restore_test.py", "    if not isinstance(snapshot_id, str) or not SNAPSHOT_ID.match(snapshot_id):", "    if not isinstance(snapshot_id, str):", False),
    ("rt-any-path", "restore_test.py", "    if paths != [root]:", "    if not isinstance(paths, list) or len(paths) != 1:", False),
    ("rt-no-path-filter", "restore_test.py", '"--json", "--path", str(live.root), "latest"]', '"--json", "latest"]', False),
    ("pw-no-location-check", "backup.py", '        real = arch.check_location(path, "restic password file")', '        real = path.resolve()', False),
    ("pw-no-root-check", "backup.py", "    if root is not None and real.is_relative_to(", "    if False and real.is_relative_to(", False),
    ("status-first-source-only", "backup_log.py", "            newest = max(times)", "            newest = times[0]", False),
    ("status-naive-time-ok", "backup_log.py", "newest if newest.utcoffset() is not None else None", "newest.replace(tzinfo=timezone.utc)", False),
    ("status-no-changes-note", "backup_log.py", "    if changed_since(archive, at):", "    if False:", False),
    ('log-any-root', 'backup_log.py', 'and entry.get("root") == str(root) and entry.get("repo") == repo)\n        except (ValueError, KeyError, TypeError, AttributeError):\n            continue  # one bad line must not hide the good ones\n        if ok and (newest', 'and entry.get("repo") == repo)\n        except (ValueError, KeyError, TypeError, AttributeError):\n            continue  # one bad line must not hide the good ones\n        if ok and (newest', False),
    ('log-any-repo', 'backup_log.py', 'and entry.get("root") == str(root) and entry.get("repo") == repo)\n        except (ValueError, KeyError, TypeError, AttributeError):\n            continue  # one bad line must not hide the good ones\n        if ok and (newest', 'and entry.get("root") == str(root))\n        except (ValueError, KeyError, TypeError, AttributeError):\n            continue  # one bad line must not hide the good ones\n        if ok and (newest', False),
    ("rt-skip-name-hash", "restore_test.py", "        if sha != match.group(1):", "        if False:", False),
    ("rt-accept-symlink", "restore_test.py", "        if path.is_symlink() or not match or", "        if not match or", False),
    ("rt-any-folder", "restore_test.py", " or path.parent != restored.originals / match.group(1)[:2]:", ":", False),
    ("rt-ignore-verify", "restore_test.py", "    bad.extend(result.problems)", "    pass", False),
    ("rt-no-marker-check", "restore_test.py", "        restored = arch.open_archive(folder)", "        restored = arch.Archive(folder)", False),
    ("rt-no-changed", "restore_test.py", "                            if now[r].read_bytes() != then[r].read_bytes())", "                            if False)", False),
    ("rt-no-sync-check", "restore_test.py", '    parent = arch.check_location(Path(tempfile.gettempdir()), "restore folder")', "    parent = Path(tempfile.gettempdir()).resolve()", False),
    ("rt-inside-archive-ok", "restore_test.py", "    if parent.is_relative_to(live_root):", "    if False:", False),
    ("rt-open-mode-ok", "restore_test.py", "    if mode & 0o077:", "    if False:", False),
    ("rt-chmod-symlinks", "restore_test.py", "            if not os.path.islink(path):\n", "            if True:\n", False),
    ("rt-no-chmod", "restore_test.py", "                os.chmod(path, 0o700)", "                pass", False),
    ("rt-no-cleanup", "restore_test.py", "            remove_tree(folder)\n        except OSError", "            pass\n        except OSError", False),
    ("rt-quiet-cleanup-failure", "restore_test.py", '            print(f"warning: restore folder not deleted', '            (lambda s: None)(f"warning: restore folder not deleted', False),
    ("cli-rt-cleanup-failure-ok", "cli.py", "    if report.cleanup_error:\n        print(restore_test.FAILED)\n        return 1", "    if report.cleanup_error:\n        print(restore_test.FAILED)\n        return 0", False),
    ("cli-backup-oserror-escapes", "cli.py", "    except (arch.ArchiveError, backup.BackupFailed, OSError) as exc:", "    except (arch.ArchiveError, backup.BackupFailed) as exc:", False),
    ("cli-rt-oserror-escapes", "cli.py", "restore_test.RestoreTestFailed, OSError) as exc:", "restore_test.RestoreTestFailed) as exc:", False),
    ("cli-rt-failure-ok", "cli.py", "        print(restore_test.FAILED)\n        return 1\n    except KeyboardInterrupt", "        print(restore_test.FAILED)\n        return 0\n    except KeyboardInterrupt", False),
    ("cli-rt-no-missing-warning", "cli.py", "    if report.missing:\n", "    if False:\n", False),
    ("fw-local-files-only-dropped", "asr_faster_whisper.py", "                                      local_files_only=True)", "                                      local_files_only=False)", False),
    ("fw-bare-model-name", "asr_faster_whisper.py", "model = whisper_model(str(model_path), device=device", "model = whisper_model(config.model, device=device", False),
    ("fw-no-hf-offline", "asr_faster_whisper.py", '    os.environ["HF_HUB_OFFLINE"] = "1"', "    pass", False),
    # ADR 0004 safety mutants (s2h). Transcription list is append-only; Corrections are never replaced.
    ("tr-again-replaces", "transcribe.py", 'current["transcriptions"].append(entry)', 'current["transcriptions"] = [entry]', False),
    ("tr-replaces-correction", "transcribe.py", 'current["transcriptions"].append(entry)', 'current["transcriptions"].append(entry); current["corrections"] = []', False),
    ("tr-failure-sets-done", "transcribe.py", 'current["processing"]["transcription"] = "failed"', 'current["processing"]["transcription"] = "done"', False),
    ("tr-prints-text", "transcribe.py", "    entry = _entry(backend, segments, sha, elapsed)\n", '    entry = _entry(backend, segments, sha, elapsed)\n    notice(" ".join(s.text for s in segments))\n', False),
    ("tr-hash-mismatch-ignored", "transcribe.py", 'if sha != audio["sha256"] or size != audio["size_bytes"]:', "if False:", False),
    ("tr-no-reread", "transcribe.py", "        current = rec.load_record(path)  # read again", "        current = record  # read again", False),
    ('tr-write-without-lock', 'transcribe.py', '        lock = lock_with_wait(archive, lock_wait, sleep, notice)\n    except ArchiveError as exc:\n        return Outcome(rec_id, "error", f"{exc}; Transcription dropped, Record left as it was")', '        lock = type("L", (), {"__exit__": lambda *a: None})()\n    except ArchiveError as exc:\n        return Outcome(rec_id, "error", f"{exc}; Transcription dropped, Record left as it was")', False),
    ("co-unchanged-adds", "correct.py", "    if text == _clean(shown_text):", "    if False:", False),
    ("co-write-without-lock", "correct.py", "    lock = lock_with_wait(archive, LOCK_WAIT_SECONDS if lock_wait is None else lock_wait, sleep, notice)\n", "    lock = type(\"L\", (), {\"__exit__\": lambda *a: None})()\n", False),
    # s2p: rules added in s2j-s2o (language limit, entry language, model files, ids) and the s2g benchmark privacy rules
    ("fw-proxy-ignores-limit", "asr_faster_whisper.py", "            results = [kept] + list(results[1:])\n", "            pass\n", False),
    ("fw-empty-limit-falls-back", "asr_faster_whisper.py", "                raise RuntimeError(f\"no allowed language ({', '.join(self.allowed)}) in the detection result\")", "                kept = row", False),
    ("fw-language-codes-unchecked", "asr_faster_whisper.py", "    if bad:\n        raise ArchiveError(f\"{source}: unknown language code", "    if False:\n        raise ArchiveError(f\"{source}: unknown language code", False),
    ("fw-auto-allowed-in-limit", "asr_faster_whisper.py", 'code not in known and not (allow_auto and code == "auto")', 'code not in known and code != "auto"', False),
    ("fw-settings-no-languages", "asr_faster_whisper.py", '            self.settings["languages"] = list(config.languages)', "            pass", False),
    ("fw-settings-no-condition", "asr_faster_whisper.py", '            self.settings["condition_on_previous_text"] = False', "            pass", False),
    ("fw-model-check-off", "asr_faster_whisper.py", "        if missing:\n            raise ArchiveError(f\"no model at", "        if False:\n            raise ArchiveError(f\"no model at", False),
    ("fw-model-files-only-bin", "asr_faster_whisper.py", "    return [name for name in MODEL_FILES if not", "    return [name for name in MODEL_FILES[:1] if not", False),
    ("bm-old-model-check", "benchmark.py", "for c in configs if fw.missing_model_files(c.model_path())]", 'for c in configs if not (c.model_path() / "model.bin").is_file()]', False),
    ("bm-model-precheck-off", "benchmark.py", "    if missing:\n        raise ArchiveError(\"model not downloaded", "    if False:\n        raise ArchiveError(\"model not downloaded", False),
    ("bm-hash-check-off", "benchmark.py", 'if sha != audio["sha256"] or size != audio["size_bytes"]:', "if False:", False),
    ("bm-folder-not-chmod", "benchmark.py", "    os.chmod(folder, 0o700)", "    pass", False),
    ("bm-report-overwrites", "benchmark.py", "os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)", "os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)", False),
    ("bm-prints-text", "benchmark.py", "                        notice(_line(run))", '                        notice(_line(run) + " " + " ".join(s.text for s in run.segments))', False),
    ("bm-interrupt-unmarked", "benchmark.py", "        interrupted = True", "        interrupted = False", False),
    ("tr-language-from-setting", "transcribe.py", '    language = getattr(backend, "last_language", (None, None))[0]', '    language = backend.settings.get("language")', False),
    ("rec-glob-id", "records.py", "    if not ID_RE.match(rec_id):  # the id is part", "    if False:  # the id is part", False),
    ("cli-limit-any-int", "cli.py", 'trn.add_argument("--limit", type=_positive_int,', 'trn.add_argument("--limit", type=int,', False),
    ("lock-wait-no-retry", "archive.py", "            if time.monotonic() >= deadline:\n                raise", "            if True:\n                raise", False),
    ("co-no-rescue-file", "cli.py", "        if not args.from_file:\n            saved = correct.rescue_copy(new_text)", "        if False:\n            saved = correct.rescue_copy(new_text)", False),
    ("co-rescue-readable", "correct.py", "os.O_EXCL, 0o600)\n    with os.fdopen(fd, \"w\", encoding=\"utf-8\") as handle:\n        handle.write(text)", "os.O_EXCL, 0o644)\n    with os.fdopen(fd, \"w\", encoding=\"utf-8\") as handle:\n        handle.write(text)", False),
    ("co-editor-file-readable", "correct.py", "    path = folder / f\"correct-{uuid.uuid4().hex}.txt\"\n    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)", "    path = folder / f\"correct-{uuid.uuid4().hex}.txt\"\n    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)", False),
    ("co-tmp-not-tightened", "correct.py", "    folder.mkdir(parents=True, exist_ok=True)\n    os.chmod(folder, 0o700)", "    folder.mkdir(parents=True, exist_ok=True)", False),
    ("co-hangup-not-handled", "correct.py", "previous[number] = signal.signal(number, _hangup_as_exit)", "previous[number] = signal.signal(number, signal.getsignal(number))", False),
    ("co-newer-note-silent", "correct.py", "    return len(ids) - ids.index(root) - 1", "    return 0", False),
    # Slice 1 (ADR 0006): safety mutants for `va items` and the cloud path.
    ("items-cloud-default-on", "cloud.py", "    cloud: bool = False\n", "    cloud: bool = True\n", False),
    ('items-local-flag-ignored', 'items.py', '    try_cloud = cloud_on and not record["processing"].get("items_local")\n', '    try_cloud = cloud_on\n', False),
    ("items-local-flag-retry", "items.py", "            and not current[\"processing\"].get(\"items_local\")\n", "\n", False),
    ("items-text-in-send-log", "cloud.py", '"attestation": "unknown", "error": None}\n        try:', '"attestation": "unknown", "error": None, "text": messages[-1]["content"]}\n        try:', False),
    ('items-record-id-in-messages', 'items.py', 'messages = build_messages(text, entries)\n', 'messages = build_messages(text + " " + rec_id, entries)\n', False),
    ("items-rerun-over-decided", "items.py", "    if rerun and _decided(record):", "    if False:", False),
    # ADR 0007 and its amendment: a decision on the wrong Item, a lost model value or a false "by" loses data
    ("review-ignore-run", "review.py", 'if not run or run.get("created_at") != seen.run_at:', "if not run:", False),
    ("review-ignore-type-span", "review.py", 'if item["type"] != seen.type or item["span"] != seen.span:', "if False:", False),
    ("review-decide-twice", "review.py", '        if _decision(item) != "open":\n            raise ReviewError(f"{rec_id} {item_id} already has a decision', '        if False:\n            raise ReviewError(f"{rec_id} {item_id} already has a decision', False),
    ("review-model-values-lost", "review.py", 'item["model"] = {"type": item["type"], "other_name": item["other_name"], "summary": item["summary"]}', 'item["model"] = {"type": new_type, "other_name": item["other_name"], "summary": line}', False),
    ("review-by-always-owner", "review.py", '        item["decided_by"] = by\n', '        item["decided_by"] = "owner"\n', False),
    ("review-agent-reopens-owner", "review.py", 'if by == "agent" and item.get("decided_by") != "agent":', "if False:", False),
    ("review-reopen-ignore-run", "review.py", 'if not run or run.get("created_at") != run_at:', "if not run:", False),
    ("review-reopen-keeps-edit", "review.py", '        item["type"], item["other_name"], item["summary"] = model["type"], model["other_name"], model["summary"]', "        pass", False),
    ("review-undo-any-decided-at", "review.py", ' or item.get("decided_at") != receipt.decided_at', "", False),
    ("review-no-change-log", "review.py", "    append_change(archive, change)\n", "    pass\n", False),
    ("review-page-ignore-item-snapshot", "review.py",
     "if seen.item is not None and (item != seen.item or run != seen.run):", "if False:", False),
    ("review-page-accept-stale", "review.py",
     "if seen.item is not None and not items_text_current(record, run):", "if False:", False),
    ("review-undo-ignore-sidecar", "review.py", "if _sidecar_stamp(path) != receipt.sidecar_stamp:", "if False:", False),
    ("review-page-ignore-host", "review_page.py",
     'if self.headers.get_all("Host") == [self.server.host] and self.path.startswith(self.server.route):',
     "if self.path.startswith(self.server.route):", False),
    ("review-page-ignore-token", "review_page.py",
     'if self.headers.get_all("Host") == [self.server.host] and self.path.startswith(self.server.route):',
     'if self.headers.get_all("Host") == [self.server.host]:', False),
    ("review-page-ignore-origin", "review_page.py",
     'if self.path != self.server.route or self.headers.get_all("Origin") != [self.server.origin]:',
     "if self.path != self.server.route:", False),
    ("review-page-allow-replay", "review_page.py", 'if fields.get("step") != [str(self.server.step)]:', "if False:", False),
    ("review-page-allow-audio-symlink", "review_page.py",
     " and path.resolve() == path:", ":", False),
    ("review-page-unescaped-span", "review_page.py", '{escape(item["span"])}', '{item["span"]}', False),
    ("cli-decide-refusal-ok", "cli.py", '        print(f"refused: {exc}", file=sys.stderr)\n        return 1', '        print(f"refused: {exc}", file=sys.stderr)\n        return 0', False),
    ("show-agent-as-owner", "items.py", "{decision.upper()} by the {item.get('decided_by', 'owner')}", "{decision.upper()} by the {'owner'}", False),
    # ADR 0008 T3: a silent false Event time or a false zero at the M4 gate.
    ("due-take-model-value", "items.py", 'phrase = spoken_window(item["span"])', 'phrase = item.get("due") or spoken_window(item["span"])', False),
    ("due-allow-unsure", "items.py", '        if item["type"] == "todo" and not item["unsure"]:', '        if item["type"] == "todo":', False),
    ("due-allow-non-todo", "items.py", '        if item["type"] == "todo" and not item["unsure"]:', '        if not item["unsure"]:', False),
    ("due-skip-summary-reference-check", "items.py", 'if summary is not None and references(summary) - references(item["span"]):', "if False:", False),
    ("due-allow-changed-phrase", "due.py", 'or not phrase or phrase != spoken_window(item["span"])):', "or not phrase):", False),
    ("due-allow-unchecked-clock", "due.py", 'times.get("recorded_at_status") == "clock-checked" and times.get("recorded_at_conflict") is False', 'times.get("recorded_at_conflict") is False', False),
    ("due-allow-conflicting-clock", "due.py", 'times.get("recorded_at_status") == "clock-checked" and times.get("recorded_at_conflict") is False', 'times.get("recorded_at_status") == "clock-checked"', False),
    ("due-allow-offset-free-clock", "due.py", "return stamp if stamp.utcoffset() is not None else None", 'return stamp if stamp.utcoffset() is not None else datetime.fromisoformat(value + "+00:00")', False),
    ("due-use-imported-time", "due.py", 'start = _trusted_start(record["time"])', 'start = _aware(record["sources"][0]["imported_at"])', False),
    ("due-omit-computed-basis", "due.py", 'f" ({day.isoformat()}, computed from Recorded time)"', 'f" ({day.isoformat()})"', False),
    ("due-resolve-same-weekday", "due.py", "return start.date() + timedelta(days=days) if days else None", "return start.date() + timedelta(days=days)", False),
    ("due-resolve-on-weekday", "scoring_dates.py", 'window_relation(phrase) in ("before", "by")', 'window_relation(phrase) in ("before", "by", "on")', False),
    ("due-resolve-slash-date", "scoring_dates.py", 'if kind == "date" and parts[2] is not None:\n        return key', 'if kind in ("date", "slash_date") and parts[2] is not None:\n        return ("date", *parts)', False),
    ("due-end-before-at-midnight-next-day", "due.py", 'cutoff = day if window_relation(phrase) == "before" else day + timedelta(days=1)', "cutoff = day + timedelta(days=1)", False),
    ("due-end-by-at-midnight-same-day", "due.py", 'cutoff = day if window_relation(phrase) == "before" else day + timedelta(days=1)', "cutoff = day", False),
    ("due-use-import-offset", "due.py", "tzinfo=start.tzinfo)", "tzinfo=imported.tzinfo)", False),
    ('due-carry-offset-across-change', 'due.py', '        if first < cutoff < last:\n', '        if True:\n', False),
    ("due-invent-window-for-vague-span", "scoring_dates.py", "    if len(matches) != 1 or _UNSURE_SCOPE.search(checked):", '    if not matches:\n        return "by Friday"\n    if len(matches) != 1 or _UNSURE_SCOPE.search(checked):', False),
    ("due-allow-conditional-span", "scoring_dates.py", "if len(matches) != 1 or _UNSURE_SCOPE.search(checked):", "if len(matches) != 1:", False),
    ("due-allow-approximate-span", "scoring_dates.py", 'in ("after", "opening", "approximate"):', 'in ("after", "opening"):', False),
    ("due-score-ignore-relation", "scoring_dates.py", "        found.add(current)\n", "", False),
    ("due-score-join-separate-date-and-time", "scoring_dates.py", "if previous is not None and _ADJACENT.fullmatch(text, end, hit.start()):", "if False:", False),
    ("due-score-ignore-summary", "scoring_dates.py", "return int(bool(summary - support)) + int(", "return int(", False),
    ("due-score-ignore-field", "scoring_dates.py", " + int(due is not None and (not due_refs or bool(due_refs - support)))", "", False),
    ("due-score-accept-unrecognized-field", "scoring_dates.py", "(not due_refs or bool(due_refs - support))", "bool(due_refs - support)", False),
    # Owner, 2026-12-13: soft wording gets no Event time; a fraction of noon is not noon.
    ("due-allow-soft-wording", "scoring_dates.py", '    if _soft_wording(checked):\n        return None\n', '', False),
    ("due-soft-no-nfc", "scoring_dates.py", 'checked = unicodedata.normalize("NFC", span)', 'checked = span', False),
    ("due-unsure-no-nfc", "scoring_dates.py", 'or _UNSURE_SCOPE.search(checked):', 'or _UNSURE_SCOPE.search(span):', False),
    ("due-soft-allow-might", "scoring_dates.py", 'might|could|should|would|', 'could|should|would|', False),
    ("due-soft-allow-could", "scoring_dates.py", 'might|could|should|would|', 'might|should|would|', False),
    ("due-soft-allow-should", "scoring_dates.py", 'might|could|should|would|', 'might|could|would|', False),
    ("due-soft-allow-would", "scoring_dates.py", '|would|probably|oughta)', '|probably|oughta)', False),
    ("due-soft-allow-probably", "scoring_dates.py", '|probably|oughta)', '|oughta)', False),
    ("due-soft-allow-oughta", "scoring_dates.py", 'probably|oughta)', 'probably)', False),
    ("due-soft-allow-d", "scoring_dates.py", '    r"[\'’]d\\b",\n', '', False),
    ("due-soft-allow-ought-to", "scoring_dates.py", 'r"\\bought to\\b"', 'r"(?!)"', False),
    ("due-soft-allow-hope-to", "scoring_dates.py", 'r"\\bhop(?:e|es|ed|ing) to\\b"', 'r"(?!)"', False),
    ("due-soft-allow-may", "scoring_dates.py", 'r"\\b(?-i:may|MAY)\\b"', 'r"(?!)"', False),
    ("due-soft-allow-capital-may", "scoring_dates.py", '(?-i:may|MAY)', '(?-i:may)', False),
    ("due-soft-block-month-may", "scoring_dates.py", '(?-i:may|MAY)', 'may', False),
    ("due-soft-allow-pitaisi", "scoring_dates.py", '(?:pitäi?s|vois|', '(?:vois|', False),
    ("due-soft-allow-short-pitas", "scoring_dates.py", 'pitäi?s|vois', 'pitäis|vois', False),
    ("due-soft-block-pitaa", "scoring_dates.py", 'pitäi?s|vois', 'pitä\\w*|vois', False),
    ("due-soft-allow-voisi", "scoring_dates.py", '|vois|saattai?s|', '|saattai?s|', False),
    ("due-soft-block-voissa", "scoring_dates.py", '|vois|saattai?s|', '|vois\\w*|saattai?s|', False),
    ("due-soft-allow-short-saattas", "scoring_dates.py", 'saattai?s|haluai?s', 'saattais|haluai?s', False),
    ("due-soft-allow-haluaisi", "scoring_dates.py", '|haluai?s|haluis|', '|', False),
    ("due-soft-allow-haluis", "scoring_dates.py", '|haluis|', '|', False),
    ("due-soft-allow-kannattaisi", "scoring_dates.py", '|kannattai?s|', '|', False),
    ("due-soft-block-kannattaa", "scoring_dates.py", '|kannattai?s|', '|kannatta\\w*|', False),
    ("due-soft-allow-tahtoisin", "scoring_dates.py", '|tahtoi?s|', '|', False),
    ("due-soft-allow-taitaisi", "scoring_dates.py", '|taitai?s){_ENDINGS}', '){_ENDINGS}', False),
    ("due-soft-allow-front-harmony", "scoring_dates.py", 'tte|vat|vät)?)?', 'tte|vat)?)?', False),
    ("due-soft-allow-spoken-1pl", "scoring_dates.py", 'mme|mmä|mma|', 'mme|', False),
    ("due-soft-allow-voisiksa", "scoring_dates.py", '|ks|ksä|ksää|', '|ks|', False),
    ("due-soft-no-clitics", "scoring_dates.py", '_CLITICS = r"(?:ko|kö|han|hän|pa|pä|kin|kaan|kään|ki|kaa|kää|ks|ksä|ksää|s|sä|sää|mä|mää)*"', '_CLITICS = ""', False),
    ("due-soft-allow-passive-conditional", "scoring_dates.py", '(?:pidettäi?s|voitai?s|saatettai?s|haluttai?s|kannatettai?s|tahdottai?s|taidettai?s)', '(?!)', False),
    ("due-soft-allow-short-passive", "scoring_dates.py", 'pidettäi?s|voitai?s', 'pidettäis|voitais', False),
    ("due-soft-allow-saattaa", "scoring_dates.py", '(?:saatan|saatat|saattaa|saatamme|saatatte|saattavat|saatetaan)', '(?!)', False),
    ("due-soft-allow-saattoi", "scoring_dates.py", '(?:saatoin|saatoit|saattoi|saatoimme|saatoitte|saattoivat|saatettiin)', '(?!)', False),
    ("due-soft-allow-saattanut", "scoring_dates.py", '(?:saattanut|saattaneet|saattanee|saattanevat)', '(?!)', False),
    ("due-soft-allow-taitaa", "scoring_dates.py", '(?:taidan|taidat|taitaa|taidamme|taidatte|taitavat|taidetaan)', '(?!)', False),
    ("due-soft-allow-taisi", "scoring_dates.py", '(?:taisin|taisit|taisi|taisimme|taisitte|taisivat|taidettiin|tainnut|tainneet)', '(?!)', False),
    ("due-soft-allow-varmaan", "scoring_dates.py", '(?:varmaan|varmaa|luultavasti|vaikka)', '(?:varmaa|luultavasti|vaikka)', False),
    ("due-soft-allow-short-varmaa", "scoring_dates.py", 'varmaan|varmaa|', 'varmaan|', False),
    ("due-soft-block-varmasti", "scoring_dates.py", 'varmaan|varmaa|', 'varma\\w*|', False),
    ("due-soft-allow-luultavasti", "scoring_dates.py", '|luultavasti|vaikka)', '|vaikka)', False),
    ("due-soft-allow-vaikka", "scoring_dates.py", 'luultavasti|vaikka)', 'luultavasti)', False),
    ("due-soft-allow-kai", "scoring_dates.py", 'r"\\b(?-i:kai)(?:han|pa|keti)?\\b"', 'r"(?!)"', False),
    ("due-soft-block-name-kai", "scoring_dates.py", '(?-i:kai)', 'kai', False),
    ("due-soft-allow-ehka-clitics", "scoring_dates.py", 'rf"\\b(?:ehkä|jos){_CLITICS}\\b",', 'r"(?!)",', False),
    ("due-soft-allow-olisi-hyva", "scoring_dates.py", '(?: \\w+)? hyvä\\w*"', '(?!)"', False),
    ("due-soft-allow-ois-hyva", "scoring_dates.py", '(?:olisi?|oisi?)', '(?:olisi?)', False),
    ("due-soft-allow-czech-bych", "scoring_dates.py", 'r"\\b(?:kdy)?(?:bych|bychom|bychme|bys|bysem|bysme|byste)\\b"', 'r"(?!)"', False),
    ("due-soft-allow-bylo-by-dobre", "scoring_dates.py", 'r"\\b(?:bylo by|by bylo) dobr[éý]\\b"', 'r"(?!)"', False),
    ("due-soft-allow-snad", "scoring_dates.py", '(?:snad|asi|nejspíše?)', '(?:asi|nejspíše?)', False),
    ("due-soft-allow-asi", "scoring_dates.py", '(?:snad|asi|nejspíše?)', '(?:snad|nejspíše?)', False),
    ("due-soft-allow-nejspis", "scoring_dates.py", '(?:snad|asi|nejspíše?)', '(?:snad|asi)', False),
    ("due-soft-allow-czech", "scoring_dates.py", ' or all(part.search(span) for part in _CZECH_CONDITIONAL)', '', False),
    ("due-soft-czech-one-part-enough", "scoring_dates.py", 'all(part.search(span) for part in _CZECH_CONDITIONAL)', 'any(part.search(span) for part in _CZECH_CONDITIONAL)', False),
    ("due-soft-allow-mohl", "scoring_dates.py", '(?:mohl|měl|chtěl)', '(?:měl|chtěl)', False),
    ("due-soft-allow-mel", "scoring_dates.py", '(?:mohl|měl|chtěl)', '(?:mohl|chtěl)', False),
    ("due-soft-allow-chtel", "scoring_dates.py", '(?:mohl|měl|chtěl)', '(?:mohl|měl)', False),
    ("due-soft-allow-rad", "scoring_dates.py", '|rád[aiyo]?)', ')', False),
    ("due-soft-allow-kdyby", "scoring_dates.py", 'rf"\\b(?:kdy)?by\\b', 'rf"\\bby\\b', False),
    ("due-soft-block-english-by", "scoring_dates.py", '(?! {_ENGLISH_AFTER_BY}\\b)', '', False),
    ("due-soft-english-by-anywhere", "scoring_dates.py", '(?! {_ENGLISH_AFTER_BY}\\b)', '(?! )', False),
    ("due-noon-fraction-is-noon", "scoring_dates.py", '({_NUMBER}|noon|midnight)', '({_NUMBER})', False),
    ("due-noon-hyphen-is-noon", "scoring_dates.py", '(quarter|half)[ -](past|to)[ -]', '(quarter|half) (past|to) ', False),
    ("due-midnight-to-is-noon-to", "scoring_dates.py", '_clock((named - 1) % 24, 60 - minutes)', '_clock((named - 1) % 12 or 11, 60 - minutes)', False),
    ("due-midnight-is-hour-twelve", "scoring_dates.py", '_NAMED_HOURS = {"noon": 12, "midnight": 0}', '_NAMED_HOURS = {"noon": 12, "midnight": 12}', False),
    # M4 end review (docs/M4_END_REVIEW.md): the late-import marker, the Todo pass, the re-run, the score and lags.
    # A file under ../../scripts is outside the package. The three True ones are equivalent (the review says why).
    ('due-passed-flag-off', 'due.py', '    if start and imported:\n        line += _import_marker', '    if False:\n        line += _import_marker', False),
    ('due-may-have-passed-silent', 'due.py', '            return MAY_HAVE_PASSED\n', '            return ""\n', False),
    ('due-passed-under-summer-only', 'due.py', 'tzinfo=timezone(STANDARD)', 'tzinfo=timezone(SUMMER)', False),
    ('cli-pass-ignores-switch', 'cli.py', 'todo_pass_on = route is not None and config.todo_pass', 'todo_pass_on = route is not None', False),
    ('cli-rerun-ignores-pass-switch', 'cli.py', '    if not (config.cloud and config.todo_pass):', '    if not config.cloud:', False),
    ('cli-rerun-dry-run-off', 'cli.py', '    if args.dry_run:\n        print("Todo-pass re-run, dry run', '    if False:\n        print("Todo-pass re-run, dry run', False),
    ('cloud-todo-pass-default-on', 'cloud.py', '    todo_pass: bool = False  #', '    todo_pass: bool = True  #', False),
    ('skip-no-excluded', 'cli.py', '        skip.update(sampling.read_excluded(archive))', '        pass', False),
    ('skip-no-sample', 'cli.py', '            skip.update(ids)', '            pass', False),
    ('scope-ignores-labelled', 'items.py', 'if processing.get("items_local") or record["id"] in run.pass_skip:', 'if processing.get("items_local"):', False),
    ('rerun-ignores-labelled', 'items.py', '    if record["id"] in pass_skip:\n        return "labelled"', '    if False:\n        return "labelled"', False),
    ('blocker-ignores-labelled', 'items.py', 'if record["processing"].get("items_local") or record["id"] in pass_skip:', 'if record["processing"].get("items_local"):', False),
    ('pending-marked-held-test', 'items.py', 'and processing.get("todo_pass") == "retry" and record["id"] not in held_test \\', 'and processing.get("todo_pass") == "retry" \\', True),
    ('pending-held-test', 'items.py', '            if record["id"] in held_test:\n                continue', '            if False:\n                continue', False),
    ('cloud-only-test-sample', 'cli.py', '        if args.ids[0] in _items_test_sample(archive):', '        if False:', False),
    ('blocker-ignores-decided', 'items.py', '    if _decided(record):\n        return "an Item has a decision; Items kept"\n    if record["processing"]', '    if False:\n        return "an Item has a decision; Items kept"\n    if record["processing"]', False),
    ('blocker-ignores-local', 'items.py', 'if record["processing"].get("items_local") or record["id"] in pass_skip:', 'if record["id"] in pass_skip:', True),
    ('blocker-ignores-where', 'items.py', '    if run.get("where") != "cloud" and not no_model:', '    if False:', False),
    ('blocker-ignores-transcription', 'items.py', '    if run.get("transcription_id") != entry["id"]:\n        return "a newer Transcription; run --again', '    if False:\n        return "a newer Transcription; run --again', False),
    ('rerun-ignores-decided', 'items.py', '    if _decided(record):\n        return "decided"', '    if False:\n        return "decided"', False),
    ('rerun-ignores-local', 'items.py', '    if processing.get("items_local"):\n        return "items_local"', '    if False:\n        return "items_local"', False),
    ('pass-after-local-answer', 'items.py', '        elif where == "cloud":  # never after a local answer', '        else:  # never after a local answer', False),
    ('scope-ignores-local', 'items.py', 'if processing.get("items_local") or record["id"] in run.pass_skip:', 'if record["id"] in run.pass_skip:', True),
    ('local-keeps-retry-mark', 'local.py', '                processing.pop("todo_pass", None)  # a local', '                pass  # a local', False),
    ('scope-every-done-record', 'items.py', '    return run.pass_route is not None and (processing.get("items") == "pending" or run.rerun)', '    return run.pass_route is not None', False),
    ('run-items-no-prompt-check', 'items.py', '        todo_pass_mod.check_prompt()  # before the first Record', '        pass  # before the first Record', False),
    ('rerun-no-prompt-check', 'items.py', '    todo_pass_mod.check_prompt()  # before the first send', '    pass', False),
    ('prompt-check-any-sha', 'todo_pass.py', 'if prompt is None or prompt_sha256(prompt) != PROMPT_SHA256:', 'if prompt is None:', False),
    ('pass-only-id-in-payload', 'items.py', '        reply = _ask_cloud(run, rec_id, pass_messages(text, entries), run.pass_route, "Todo-pass")\n        if reply is None and not add_only:', '        reply = _ask_cloud(run, rec_id, pass_messages(text + " " + rec_id, entries), run.pass_route, "Todo-pass")\n        if reply is None and not add_only:', False),
    ('one-pass-id-in-payload', 'items.py', '            reply = _ask_cloud(run, rec_id, pass_messages(text, entries), run.pass_route, "Todo-pass")\n            if reply is None:\n                pass_failed', '            reply = _ask_cloud(run, rec_id, pass_messages(text + " " + rec_id, entries), run.pass_route, "Todo-pass")\n            if reply is None:\n                pass_failed', False),
    ('pass-reads-correction', 'items.py', '    return record["transcriptions"][-1] if record["transcriptions"] else None', '    return (record["corrections"] or record["transcriptions"])[-1] if record["transcriptions"] else None', False),
    ('pass-failure-not-run-wide', 'items.py', '            run.cloud_down = True', '            pass', False),
    ('pass-only-ignores-cloud-down', 'items.py', '    if run.cloud_down:\n        return Outcome(rec_id, "pending", "cloud down in this run; retry mark kept")', '    if False:\n        return Outcome(rec_id, "pending", "cloud down in this run; retry mark kept")', False),
    ('rerun-ignores-cloud-down', 'items.py', '    if run.cloud_down:\n        return Outcome(rec_id, "not sent"', '    if False:\n        return Outcome(rec_id, "not sent"', False),
    ('pass-uses-notes2-model', 'cloud.py', '    return replace(notes_route, model=todo_pass.MODEL, reasoning=todo_pass.REASONING)', '    return notes_route', False),
    ('rerun-local-fallback-guard-off', 'items.py', '            if run.rerun:  # no local fallback', '            if False:  # no local fallback', False),
    ('send-log-skipped', 'cloud.py', '            append_send(self.log_path, line)', '            pass', False),
    ('merge-drops-baseline', 'todo_pass.py', '    merged = list(baseline)', '    merged = []', False),
    ('merge-compares-all-types', 'todo_pass.py', 'for item in merged if item["type"] == "todo"}', 'for item in merged}', False),
    ('merge-no-dedupe', 'todo_pass.py', '        if key in seen:\n            continue', '        if False:\n            continue', False),
    ('merge-id-restarts', 'todo_pass.py', '    next_id = max((int(item["id"].removeprefix("it-")) for item in merged), default=0) + 1', '    next_id = 1', False),
    ('keep-todos-not-literal', 'todo_pass.py', 'item["span"].strip() and item["span"] in text]', 'item["span"].strip()]', False),
    ('keep-todos-any-type', 'todo_pass.py', 'if item["type"] == "todo" and item["span"].strip()', 'if item["span"].strip()', False),
    ('add-only-failure-no-mark', 'items.py', '            failed = True', '            return Outcome(rec_id, "pending", "Items kept", todo_pass="failed")', False),
    ('pass-only-no-run-recheck', 'items.py', '        if why is None and (not same or current.get("items_run") != record.get("items_run")):', '        if False:', False),
    ('pass-only-no-recheck', 'items.py', '        if why:\n            return Outcome(rec_id, "pending", f"{why} (changed meanwhile)")', '        if False:\n            return Outcome(rec_id, "pending", f"{why} (changed meanwhile)")', False),
    ('rerun-group-not-rechecked', 'items.py', '    if now != group:', '    if False:', False),
    ('rerun-other-prompt-full', 'items.py', '    return "other prompt"', '    return RERUN_FULL', False),
    ('retry-mark-never-set', 'items.py', '        mark = in_scope and pass_info is None and not current["processing"].get("items_local")', '        mark = False', False),
    ('rerun-no-lock-recheck', 'items.py', '        if (run.cloud_only or run.rerun) and (current["processing"].get("items_local")', '        if False and (current["processing"].get("items_local")', False),
    ('rerun-no-pre-send-check', 'items.py', '            if run.cloud_only or run.rerun:\n                # Check changes', '            if False:\n                # Check changes', False),
    ('rerun-unclear-replaces-good', 'items.py', 'and (run.cloud_only or run.rerun or current_local)):', 'and (run.cloud_only or current_local)):', False),
    ('event-time-on-dismissed', 'due.py', ' or item.get("decision") == "dismissed"', '', False),
    ('score-dates-exit-zero', 'cli.py', '    return int(mark is False or (args.engine == "cloud" and report["unsupported_date_fields"] > 0))', '    return int(mark is False)', False),
    ('score-recall-60', 'scoring.py', 'passed = 10 * recall["typed_hits"] >= 7 * recall["labels"] and 2 * hits >= items', 'passed = 10 * recall["typed_hits"] >= 6 * recall["labels"] and 2 * hits >= items', False),
    ('score-no-precision', 'scoring.py', 'passed = 10 * recall["typed_hits"] >= 7 * recall["labels"] and 2 * hits >= items', 'passed = 10 * recall["typed_hits"] >= 7 * recall["labels"]', False),
    ('score-explicit-always', 'scoring.py', '    explicit_only = explicit["labels"] >= 10', '    explicit_only = True', False),
    ('score-stale-run-ok', 'scoring.py', '    if run.get("transcription_id") != entry["id"]:\n        raise ScoringError("stale_items_run"', '    if False:\n        raise ScoringError("stale_items_run"', False),
    ('score-wrong-run-ok', 'scoring.py', '        raise ScoringError("wrong_items_run", [rec_id])', '        pass', False),
    ('lags-trust-unchecked-clock', 'scoring.py', 'if (candidate is not None and time.get("recorded_at_status") == "clock-checked"', 'if (candidate is not None', False),
    ('lags-last-import', 'scoring.py', '    imported = _timestamp(record["sources"][0]["imported_at"])', '    imported = _timestamp(record["sources"][-1]["imported_at"])', False),
    ('lags-no-manifest-check', '../../scripts/todo_pass_trial.py', '    manifest = _lag_input(folder / "manifest.json")\n    test_ids = labels.read_sample(store)["test"]\n    if test_ids != manifest["groups"]["test"]:', '    manifest = _lag_input(folder / "manifest.json")\n    test_ids = labels.read_sample(store)["test"]\n    if False:', False),
    ('lags-no-pin-check', '../../scripts/todo_pass_trial.py', '        if (record["id"] != rec_id or run["transcription_id"]', '        if False and (record["id"] != rec_id or run["transcription_id"]', False),
    ('lags-private-folder-off', '../../scripts/todo_pass_trial.py', '    _private_folder(folder)\n    manifest = _lag_input', '    manifest = _lag_input', False),
]


def run_tests(tree: Path) -> dict[str, str]:
    """Return failing tests and their failure kinds (empty dict = the suite passes)."""
    env = dict(os.environ, PYTHONPATH=str(tree / "src"), PYTHONDONTWRITEBYTECODE="1",
               VOICE_ARCHIVE_SKIP_REAL_RESTIC="1",  # slow; the fake-runner tests catch the same mutants
               VOICE_ARCHIVE_SKIP_REAL_ASR="1")  # slow; the fake-WhisperModel tests catch the fw-* mutants
    env.pop("VOICE_ARCHIVE_ROOT", None)
    env["VOICE_ARCHIVE_STATE"] = str(tree.with_name(tree.name + "-state"))
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=tree, env=env, capture_output=True, text=True, timeout=300,
    )
    failing = {}
    for kind, test, traceback in re.findall(
        # a test with a docstring has its first line between the test name and the dashes
        r"^(FAIL|ERROR): ([^\n]+)\n(?:(?!-{70})[^\n]*\n)?-{70}\n(.*?)(?=^[=-]{70}\n|\Z)", proc.stderr, re.M | re.S,
    ):
        if "unittest.loader._FailedTest" in test or re.search(
            r"^(?:SyntaxError|IndentationError|TabError|ImportError|ModuleNotFoundError):", traceback, re.M,
        ):
            kind = "IMPORT OR SYNTAX"
        failing[test] = kind
    if proc.returncode != 0 and not failing:
        failing["<suite did not run>"] = "SUITE START"
    return failing


def main() -> int:
    wanted = set(sys.argv[1:])
    unknown = wanted - {m[0] for m in MUTANTS}
    if unknown:
        print(f"unknown mutant id(s): {', '.join(sorted(unknown))}")
        return 2
    mutants = [m for m in MUTANTS if not wanted or m[0] in wanted]
    stale = []  # every pattern must occur exactly once; find stale ones before a long run, not in the middle
    for mutant_id, filename, old, _new, _survivor in mutants:
        count = (ROOT / PKG / filename).read_text().count(old)
        if count != 1:
            stale.append(f"{mutant_id}: pattern found {count} times in {filename}")
    if stale:
        print("BAD MUTANT pattern(s), nothing was run:\n  " + "\n  ".join(stale))
        return 2
    survivors = []
    with tempfile.TemporaryDirectory(prefix="mutation-") as tmp:
        base = Path(tmp) / "base"
        ignore = shutil.ignore_patterns(".git", ".venv", ".claude", "node_modules")
        shutil.copytree(ROOT, base, ignore=ignore, symlinks=True)
        baseline = run_tests(base)  # a worktree has no .venv: its few launcher failures are tolerated, not hidden
        print(f"baseline: {len(baseline)} failure(s); only new failures count")
        for failure in sorted(baseline):
            print(f"  {baseline[failure]}: {failure}")
        if any(kind in ("IMPORT OR SYNTAX", "SUITE START") for kind in baseline.values()):
            print("Baseline could not load the full suite.")
            return 2
        for mutant_id, filename, old, new, expected_survivor in mutants:
            tree = Path(tmp) / mutant_id
            shutil.copytree(base, tree, symlinks=True)
            target = tree / PKG / filename
            text = target.read_text()
            if text.count(old) != 1:
                print(f"BAD MUTANT {mutant_id}: pattern found {text.count(old)} times")
                return 2
            target.write_text(text.replace(old, new))
            failures = run_tests(tree)
            new_failures = failures.keys() - baseline.keys()
            test_failures = {failure for failure in new_failures if failures[failure] in ("FAIL", "ERROR")}
            note = "" if test_failures else ("  (expected: tests cannot see it)" if expected_survivor else "  <-- GAP")
            print(f"{'killed  ' if test_failures else 'SURVIVED'} {mutant_id}{note}")
            if test_failures:
                test = min(test_failures, key=lambda failure: (failures[failure] != "FAIL", failure))
                print(f"  killing test ({failures[test]}): {test}")
            for failure in sorted(new_failures - test_failures):
                print(f"  {failures[failure]}: {failure}")
            if not test_failures and not expected_survivor:
                survivors.append(mutant_id)
            shutil.rmtree(tree)
    print(f"\n{len(mutants)} mutants, {len(survivors)} unexpected survivor(s)")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
